# © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
"""Faux serveur M-Files pour les tests : un vrai serveur gRPC local qui répond avec les messages du
paquet officiel ``mfiles-grpc`` (mêmes services, mêmes champs, mêmes erreurs dans les en-têtes de fin).

Il ne reproduit que ce que le connecteur appelle, avec les comportements que la documentation décrit
(pagination par clé, « non supprimé », dernières versions, droits effectifs, blocs de 4 Mio, session
qui expire, codes d'erreur). Il ne prouve rien sur un vrai coffre : il fige notre lecture de la
documentation (ADR-0085).
"""

from __future__ import annotations

import base64
import hashlib
import os
import secrets
from concurrent import futures
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

import grpc
import httpx
from google.protobuf.timestamp_pb2 import Timestamp
from mfiles import (
    IRPCLogin_pb2,
    IRPCLogin_pb2_grpc,
    IRPCLoginsAdmin_pb2,
    IRPCLoginsAdmin_pb2_grpc,
    IRPCObjectOperations_pb2,
    IRPCObjectOperations_pb2_grpc,
    IRPCPropertyDefs_pb2,
    IRPCPropertyDefs_pb2_grpc,
    IRPCQueryVersion_pb2,
    IRPCQueryVersion_pb2_grpc,
    IRPCSearch_pb2,
    IRPCSearch_pb2_grpc,
    IRPCUsersAdmin_pb2,
    IRPCUsersAdmin_pb2_grpc,
    IRPCVault_pb2,
    IRPCVault_pb2_grpc,
    IRPCVaults_pb2,
    IRPCVaults_pb2_grpc,
    enums_pb2,
    structs_pb2,
)

VAULT = "{0A1B2C3D-4E5F-4A6B-8C7D-9E0F1A2B3C4D}"
SERVER_LEVEL = "{00000000-0000-0000-0000-000000000000}"  # session sur le serveur, sans coffre
SESSION_KEY = "mfiles-session-id-bin"
E_AUTHENTICATION_FAILED = 0x8004001A
E_NOT_FOUND = 0x8004000B
E_ACCESS_DENIED = 0x800407E4
E_LACKING_VAULT_RIGHTS = 0x800400A9
E_UNKNOWN_VAULT = 0x80040020
E_INVALIDARG = 0x80070057
CLASSES = {0: "Document", 1: "Contrat", 2: "Note de service"}
IDP = "https://login.exemple.test"
OAUTH_ASSEMBLY = "MFiles.AuthenticationProviders.OAuth"
PLUGIN = "MFLoginService.Default"


class FakeIdP:
    """Faux fournisseur d'identité (M-Files Login Service ou Entra ID) : code + PKCE, jetons de
    rafraîchissement qui changent à chaque usage, l'ancien étant aussitôt refusé (invalid_grant)."""

    def __init__(self) -> None:
        self.client_id = "ragoria-client"
        self.codes: dict[str, tuple[str, str]] = {}  # code -> (défi PKCE, adresse de retour)
        self.refresh_tokens: set[str] = set()
        self.id_tokens: set[str] = set()
        self.refreshes = 0
        self.with_refresh_token = True

    def authorize(self, challenge: str, redirect_uri: str) -> str:
        code = secrets.token_urlsafe(16)
        self.codes[code] = (challenge, redirect_uri)
        return code

    def _issue(self) -> dict:
        id_token = secrets.token_urlsafe(24)
        self.id_tokens.add(id_token)
        body = {"id_token": id_token, "access_token": secrets.token_urlsafe(24), "expires_in": 3600}
        if self.with_refresh_token:
            refresh = secrets.token_urlsafe(24)
            self.refresh_tokens.add(refresh)
            body["refresh_token"] = refresh
        return body

    def transport(self) -> httpx.MockTransport:
        def handle(request: httpx.Request) -> httpx.Response:
            if request.url != httpx.URL(f"{IDP}/token") or request.method != "POST":
                return httpx.Response(404)
            form = dict(httpx.QueryParams(request.content.decode()))
            if form.get("client_id") != self.client_id:
                return httpx.Response(400, json={"error": "invalid_client"})
            if form.get("grant_type") == "authorization_code":
                challenge, back = self.codes.pop(form.get("code", ""), ("", ""))
                verifier = form.get("code_verifier", "")
                digest = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
                if not challenge or digest != challenge or form.get("redirect_uri") != back:
                    return httpx.Response(400, json={"error": "invalid_grant"})
                return httpx.Response(200, json=self._issue())
            if form.get("grant_type") == "refresh_token":
                token = form.get("refresh_token", "")
                if token not in self.refresh_tokens:
                    return httpx.Response(400, json={"error": "invalid_grant"})
                self.refresh_tokens.discard(token)  # rotation : l'ancien ne sert plus
                self.refreshes += 1
                return httpx.Response(200, json=self._issue())
            return httpx.Response(400, json={"error": "unsupported_grant_type"})

        return httpx.MockTransport(handle)


def _ts(when: datetime) -> Timestamp:
    t = Timestamp()
    t.FromDatetime(when)
    return t


@dataclass
class FakeFile:
    id: int
    title: str
    extension: str
    content: bytes
    version: int = 1


@dataclass
class FakeObject:
    type: int
    id: int
    title: str
    class_id: int
    created: datetime
    modified: datetime
    version: int = 1
    files: list[FakeFile] = field(default_factory=list)
    readers: set[int] = field(default_factory=set)  # utilisateurs qui voient l'objet (droits effectifs)
    named_acl: int | None = -1
    deleted: bool = False
    single_file: bool = True
    effective_denied: bool = False  # droits illisibles pour le compte technique


class FakeMFiles:
    def __init__(self, pair: tuple[bytes, bytes] | None = None) -> None:
        self.username, self.password, self.domain = "ragoria-lecture", "secret-de-test", "ENTREPRISE"
        self.users = {
            1: ("Administrateur", "admin", "admin@entreprise.bj"),
            10: ("Alice Adjovi", "alice", "alice@entreprise.bj"),
            11: ("Bruno Houngbo", "bruno", "bruno@entreprise.bj"),
            12: ("Chantal Dossou", "ENTREPRISE\\chantal", "chantal@entreprise.bj"),
            20: ("Ragoria (lecture)", "ragoria-lecture", ""),
        }
        self.groups = {1: ("Tous les utilisateurs internes", [1, 10, 11, 12, 20]), 5: ("Juridique", [10, 12])}
        self.technical_user = 20
        self.technical_admin = True  # droit « gérer les utilisateurs »
        self.see_deleted = True
        self.effective_supported = True
        self.objects: dict[tuple[int, int], FakeObject] = {}
        self.clock = datetime(2026, 12, 1, 8, 0, tzinfo=UTC)
        self.sessions: set[bytes] = set()
        self.logins = 0
        self.keepalives = 0
        self.downloads: dict[int, tuple[bytes, bool]] = {}
        self.open_downloads: set[int] = set()
        self.corrupt_next_download = False
        self.calls: list[str] = []
        self.idp = FakeIdP()
        self.oauth_enabled = True
        self.vaults = {VAULT: "Archives générales"}
        self._next_id = 100
        self._next_file = 500
        self._next_download = 1
        self.server = grpc.server(futures.ThreadPoolExecutor(max_workers=4))
        IRPCLogin_pb2_grpc.add_IRPCLoginServicer_to_server(_Login(self), self.server)
        IRPCQueryVersion_pb2_grpc.add_IRPCQueryVersionServicer_to_server(_QueryVersion(self), self.server)
        IRPCVault_pb2_grpc.add_IRPCVaultServicer_to_server(_Vault(self), self.server)
        IRPCVaults_pb2_grpc.add_IRPCVaultsServicer_to_server(_Vaults(self), self.server)
        IRPCUsersAdmin_pb2_grpc.add_IRPCUsersAdminServicer_to_server(_UsersAdmin(self), self.server)
        IRPCLoginsAdmin_pb2_grpc.add_IRPCLoginsAdminServicer_to_server(_LoginsAdmin(self), self.server)
        IRPCPropertyDefs_pb2_grpc.add_IRPCPropertyDefsServicer_to_server(_PropertyDefs(self), self.server)
        IRPCSearch_pb2_grpc.add_IRPCSearchServicer_to_server(_Search(self), self.server)
        IRPCObjectOperations_pb2_grpc.add_IRPCObjectOperationsServicer_to_server(_Objects(self), self.server)
        if pair is None:
            self.port = self.server.add_insecure_port("127.0.0.1:0")
        else:  # (certificat, clé) en PEM : serveur chiffré, certificat de l'entreprise (ADR-0114)
            self.port = self.server.add_secure_port("127.0.0.1:0", grpc.ssl_server_credentials([(pair[1], pair[0])]))
        self.server.start()

    @property
    def address(self) -> str:
        return f"127.0.0.1:{self.port}"

    def stop(self) -> None:
        self.server.stop(None)

    # ------------------------------------------------------------------ données de test

    def tick(self) -> datetime:
        self.clock += timedelta(seconds=7)
        return self.clock

    def add_document(
        self,
        title: str,
        text: str,
        readers=(10, 11, 20),
        class_id: int = 1,
        extension: str = "txt",
        files: list[tuple[str, str]] | None = None,
    ) -> FakeObject:
        self._next_id += 1
        when = self.tick()
        obj = FakeObject(0, self._next_id, title, class_id, when, when, readers=set(readers))
        for name, body in files or [(title, text)]:
            self._next_file += 1
            obj.files.append(FakeFile(self._next_file, name, extension, body.encode()))
        obj.single_file = len(obj.files) == 1
        self.objects[(0, obj.id)] = obj
        return obj

    def modify(self, obj: FakeObject, text: str) -> None:
        obj.files[0].content = text.encode()
        obj.files[0].version += 1
        obj.version += 1
        obj.modified = self.tick()

    def delete(self, obj: FakeObject) -> None:
        obj.deleted = True
        obj.version += 1
        obj.modified = self.tick()

    def destroy(self, obj: FakeObject) -> None:
        del self.objects[(obj.type, obj.id)]

    def expire_sessions(self) -> None:
        self.sessions.clear()

    # ------------------------------------------------------------------ outils du serveur

    def fail(self, context, code: int, message: str):
        signed = code - (1 << 32) if code >= 1 << 31 else code
        stack = structs_pb2.RPCErrorInfoArray(value=[structs_pb2.RPCErrorInfo(error_code=signed, description=message)])
        context.set_trailing_metadata((("mfiles-error-serialized-bin", stack.SerializeToString()),))
        context.abort(grpc.StatusCode.UNKNOWN, message)

    def check(self, context, name: str) -> None:
        self.calls.append(name)
        session = dict(context.invocation_metadata()).get(SESSION_KEY)
        if session not in self.sessions:
            context.abort(
                grpc.StatusCode.UNAUTHENTICATED, "The current session with M-Files Server is no longer valid."
            )

    def visible(self, obj: FakeObject) -> bool:
        return self.technical_user in obj.readers and (not obj.deleted or self.see_deleted)

    def version_ex(self, obj: FakeObject) -> structs_pb2.ObjectVersionEx:
        files = [
            structs_pb2.File(
                file_ver=structs_pb2.FileVer(
                    file_id=structs_pb2.FileID(internal_id=f.id),
                    type=enums_pb2.FILE_VER_TYPE_SPECIFIC,
                    internal_version=f.version,
                ),
                title=f.title,
                extension=f.extension,
                size=len(f.content),
                md5_checksum=hashlib.md5(f.content, usedforsecurity=False).hexdigest(),
            )
            for f in obj.files
        ]
        return structs_pb2.ObjectVersionEx(
            version_info=structs_pb2.ObjectVersion(
                version=structs_pb2.ObjVerVersion(
                    type=enums_pb2.OBJ_VER_VERSION_TYPE_SPECIFIC, internal_version=obj.version
                ),
                title=obj.title,
                is_single_file_object=obj.single_file,
                last_modified_at_utc=_ts(obj.modified),
                files=files,
            ),
            object_info=structs_pb2.ObjectLevelInfo(
                obj_id=structs_pb2.ObjID(type=obj.type, item_id=structs_pb2.ItemID(internal_id=obj.id)),
                created_at_utc=_ts(obj.created),
                guid=f"{{FAKE-{obj.id}}}",
                options=enums_pb2.ITEMFLAGS(is_deleted=obj.deleted),
            ),
        )

    def properties(self, obj: FakeObject) -> structs_pb2.PropertyValueArray:
        def lookup(vl: int, item: int, name: str) -> structs_pb2.TypedValue:
            info = structs_pb2.ItemInfo(
                obj_id=structs_pb2.ObjID(type=vl, item_id=structs_pb2.ItemID(internal_id=item)), name=name
            )
            return structs_pb2.TypedValue(
                type=enums_pb2.DATATYPE_LOOKUP,
                data=structs_pb2.TypedValueUnion(lookup=structs_pb2.Lookup(value_list_item_info=info)),
            )

        return structs_pb2.PropertyValueArray(
            value=[
                structs_pb2.PropertyValue(
                    property_def=0,
                    value=structs_pb2.TypedValue(
                        type=enums_pb2.DATATYPE_TEXT, data=structs_pb2.TypedValueUnion(text=obj.title)
                    ),
                ),
                structs_pb2.PropertyValue(
                    property_def=20,
                    value=structs_pb2.TypedValue(
                        type=enums_pb2.DATATYPE_TIMESTAMP, data=structs_pb2.TypedValueUnion(timestamp=_ts(obj.created))
                    ),
                ),
                structs_pb2.PropertyValue(
                    property_def=21,
                    value=structs_pb2.TypedValue(
                        type=enums_pb2.DATATYPE_TIMESTAMP, data=structs_pb2.TypedValueUnion(timestamp=_ts(obj.modified))
                    ),
                ),
                structs_pb2.PropertyValue(property_def=25, value=lookup(-1, 10, "Alice Adjovi")),
                structs_pb2.PropertyValue(property_def=100, value=lookup(1, obj.class_id, CLASSES[obj.class_id])),
            ]
        )


class _Login(IRPCLogin_pb2_grpc.IRPCLoginServicer):
    def __init__(self, fake: FakeMFiles) -> None:
        self.f = fake

    def LogIn(self, request, context):  # noqa: N802 - nom de la méthode gRPC
        f = self.f
        f.logins += 1
        if request.login_data.vault_guid != SERVER_LEVEL and request.login_data.vault_guid not in f.vaults:
            f.fail(context, E_UNKNOWN_VAULT, "The vault was not found.")
        if request.authentication_data.type == enums_pb2.AUTH_DATA_TYPE_PLUGIN:
            plugin = request.authentication_data.data.plugin
            token = next((v.value.data.text for v in plugin.auth_data if v.key == "Token"), "")
            if plugin.plugin_name != PLUGIN or token not in f.idp.id_tokens:
                f.fail(context, E_AUTHENTICATION_FAILED, "Authentication failed.")
            return self._session(context, "alice")
        cred = request.authentication_data.data.credentials
        ok = cred.username == f.username and cred.password == f.password
        if cred.type == enums_pb2.CREDENTIALS_TYPE_WINDOWS:
            ok = ok and cred.domain == f.domain
        if request.authentication_data.type != enums_pb2.AUTH_DATA_TYPE_CREDENTIALS or not ok:
            f.fail(context, E_AUTHENTICATION_FAILED, "Authentication failed.")
        return self._session(context, f.username)

    def _session(self, context, account: str):
        f = self.f
        session = os.urandom(48)
        f.sessions.add(session)
        access = structs_pb2.SessionAccess(
            vault_access=enums_pb2.VaultAccess(
                see_all_objects=True, see_deleted_objects=f.see_deleted, manage_users=f.technical_admin
            )
        )
        return IRPCLogin_pb2.LogInResponse(
            session_data=structs_pb2.SessionData(
                session_id=session,
                account_name=account,
                keep_alive_interval_in_seconds=450,
                access_rights=access,
                vault_data=structs_pb2.VaultData(user_id=f.technical_user),
            )
        )

    def GetAuthenticationConfiguration(self, request, context):  # noqa: N802 - sans session
        f = self.f
        if not f.oauth_enabled:
            return IRPCLogin_pb2.GetAuthenticationConfigurationResponse()

        def values(**kv) -> structs_pb2.NamedValueArray:
            return structs_pb2.NamedValueArray(
                value=[
                    structs_pb2.NamedValue(
                        key=k,
                        value=structs_pb2.TypedValue(
                            type=enums_pb2.DATATYPE_TEXT, data=structs_pb2.TypedValueUnion(text=v)
                        ),
                    )
                    for k, v in kv.items()
                ]
            )

        plugin = structs_pb2.PluginInfo(
            name=PLUGIN,
            assembly_name=OAUTH_ASSEMBLY,
            is_default=True,
            system_configuration=values(Scope="MFLoginService", VaultGUID=VAULT),
            plugin_configuration=values(
                ClientID=f.idp.client_id,
                AuthorizationEndpoint=f"{IDP}/authorize",
                TokenEndpoint=f"{IDP}/token",
                Scope="openid profile email offline_access",
                RedirectURI="http://localhost",
            ),
        )
        return IRPCLogin_pb2.GetAuthenticationConfigurationResponse(plugin_infos=[plugin])

    def KeepAlive(self, request, context):  # noqa: N802
        self.f.check(context, "KeepAlive")
        self.f.keepalives += 1
        return IRPCLogin_pb2.KeepAliveResponse()

    def LogOut(self, request, context):  # noqa: N802
        self.f.check(context, "LogOut")
        self.f.sessions.discard(dict(context.invocation_metadata()).get(SESSION_KEY))
        return IRPCLogin_pb2.LogOutResponse()


class _QueryVersion(IRPCQueryVersion_pb2_grpc.IRPCQueryVersionServicer):
    def __init__(self, fake: FakeMFiles) -> None:
        self.f = fake

    def QueryVersion(self, request, context):  # noqa: N802 - sans session (page « Authentication »)
        return IRPCQueryVersion_pb2.QueryVersionResponse(server_version=(26 << 48) | (11 << 32) | (16500 << 16))


class _Vault(IRPCVault_pb2_grpc.IRPCVaultServicer):
    def __init__(self, fake: FakeMFiles) -> None:
        self.f = fake

    def GetVault(self, request, context):  # noqa: N802
        self.f.check(context, "GetVault")
        return IRPCVault_pb2.GetVaultResponse(
            vault=structs_pb2.VaultBasic(guid=VAULT, display_name=self.f.vaults[VAULT])
        )

    def GetUsersAndUserContainers(self, request, context):  # noqa: N802
        self.f.check(context, "GetUsersAndUserContainers")
        return IRPCVault_pb2.GetUsersAndUserContainersResponse(
            users=[structs_pb2.KeyNamePair(key=k, name=v[0]) for k, v in self.f.users.items()],
            groups=[structs_pb2.UserGroupBasic(id=k, name=n, members=m) for k, (n, m) in self.f.groups.items()],
        )


class _Vaults(IRPCVaults_pb2_grpc.IRPCVaultsServicer):
    def __init__(self, fake: FakeMFiles) -> None:
        self.f = fake

    def GetVaults(self, request, context):  # noqa: N802 - coffres ouverts au compte connecté
        self.f.check(context, "GetVaults")
        return IRPCVaults_pb2.GetVaultsResponse(
            vaults=[structs_pb2.VaultBasic(guid=g, display_name=n) for g, n in self.f.vaults.items()],
            online_states=[True] * len(self.f.vaults),
        )


class _UsersAdmin(IRPCUsersAdmin_pb2_grpc.IRPCUsersAdminServicer):
    def __init__(self, fake: FakeMFiles) -> None:
        self.f = fake

    def GetUsers(self, request, context):  # noqa: N802 - droit « manage_users » exigé
        self.f.check(context, "GetUsers")
        if not self.f.technical_admin:
            self.f.fail(context, E_ACCESS_DENIED, "Access denied.")
        return IRPCUsersAdmin_pb2.GetUsersResponse(
            results=[structs_pb2.UserAccount(id=k, login_name=v[1]) for k, v in self.f.users.items()]
        )


class _LoginsAdmin(IRPCLoginsAdmin_pb2_grpc.IRPCLoginsAdminServicer):
    def __init__(self, fake: FakeMFiles) -> None:
        self.f = fake

    def GetLogins(self, request, context):  # noqa: N802
        self.f.check(context, "GetLogins")
        values = []
        for _k, (name, login, email) in self.f.users.items():
            domain, _sep, user = login.rpartition("\\")
            values.append(structs_pb2.Login(user_name=user, domain_name=domain, full_name=name, email_address=email))
        return IRPCLoginsAdmin_pb2.GetLoginsResponse(values=values)


class _PropertyDefs(IRPCPropertyDefs_pb2_grpc.IRPCPropertyDefsServicer):
    def __init__(self, fake: FakeMFiles) -> None:
        self.f = fake

    def GetPropertyDefs(self, request, context):  # noqa: N802
        self.f.check(context, "GetPropertyDefs")
        names = {0: "Nom ou titre", 20: "Créé", 21: "Dernière modification", 25: "Créé par", 100: "Classe"}
        return IRPCPropertyDefs_pb2.GetPropertyDefsResponse(
            property_defs=[structs_pb2.PropertyDef(id=k, name=v) for k, v in names.items()]
        )

    def GetObjectClassesAndGroups(self, request, context):  # noqa: N802
        self.f.check(context, "GetObjectClassesAndGroups")
        classes = [
            structs_pb2.ObjectClass(
                object_type=0,
                base_info=structs_pb2.ValueListItem(
                    item_info=structs_pb2.ItemInfo(
                        obj_id=structs_pb2.ObjID(type=1, item_id=structs_pb2.ItemID(internal_id=k)), name=v
                    )
                ),
            )
            for k, v in CLASSES.items()
        ]
        return IRPCPropertyDefs_pb2.GetObjectClassesAndGroupsResponse(classes=classes)


class _Search(IRPCSearch_pb2_grpc.IRPCSearchServicer):
    def __init__(self, fake: FakeMFiles) -> None:
        self.f = fake

    def _match(self, obj: FakeObject, c: structs_pb2.SearchCondition, context) -> bool:
        e, v = c.expression, c.value.data
        if e.type == enums_pb2.EXPRESSION_TYPE_STATUS_VALUE:
            st = e.data.status_value.type
            if st == enums_pb2.STATUS_TYPE_OBJECT_TYPE:
                return obj.type == v.lookup.value_list_item_info.obj_id.item_id.internal_id
            if st == enums_pb2.STATUS_TYPE_IS_DELETED:
                return obj.deleted == v.boolean
            if st == enums_pb2.STATUS_TYPE_OBJECT_ID and c.type == enums_pb2.CONDITION_TYPE_GREATER_THAN:
                return obj.id > v.integer
        if e.type == enums_pb2.EXPRESSION_TYPE_PROPERTY_VALUE:
            pd = e.data.property_value.property_def
            if pd == 100 and c.type == enums_pb2.CONDITION_TYPE_EQUAL:
                if c.value.type == enums_pb2.DATATYPE_MULTI_SELECT_LOOKUP:  # OU entre les valeurs
                    ids = {x.value_list_item_info.obj_id.item_id.internal_id for x in v.multi_select_lookup.values}
                    return obj.class_id in ids
                return obj.class_id == v.lookup.value_list_item_info.obj_id.item_id.internal_id
            if pd == 21 and c.type == enums_pb2.CONDITION_TYPE_GREATER_THAN_OR_EQUAL:
                return obj.modified >= v.timestamp.ToDatetime(tzinfo=UTC)
        self.f.fail(context, E_INVALIDARG, "The parameter is incorrect. (condition non simulée)")
        return False

    def SearchObjects(self, request, context):  # noqa: N802
        f = self.f
        f.check(context, "SearchObjects")
        if len(request.conditions) != 1:  # concept « Search » : exactement une liste de conditions
            f.fail(context, E_INVALIDARG, "The parameter is incorrect.")
        found = [
            o
            for o in f.objects.values()
            if f.visible(o) and all(self._match(o, c, context) for c in request.conditions[0].value)
        ]
        rules = list(request.sorting.rules.values)
        if rules and rules[0].key == -102:
            if rules[0].options.sort_descending:
                f.fail(context, E_INVALIDARG, "The content can't be sorted across all pages.")
            found.sort(key=lambda o: o.id)
        elif rules and rules[0].key == 21:
            found.sort(key=lambda o: o.modified, reverse=rules[0].options.sort_descending)
        more = bool(request.limit) and len(found) > request.limit
        if request.limit:
            found = found[: request.limit]
        return IRPCSearch_pb2.SearchObjectsResponse(
            results=[structs_pb2.SearchResultsItem(object=f.version_ex(o)) for o in found], has_more_results=more
        )


class _Objects(IRPCObjectOperations_pb2_grpc.IRPCObjectOperationsServicer):
    def __init__(self, fake: FakeMFiles) -> None:
        self.f = fake

    def _get(self, obj_id: structs_pb2.ObjID) -> FakeObject | None:
        obj = self.f.objects.get((obj_id.type, obj_id.item_id.internal_id))
        return obj if obj is not None and self.f.visible(obj) else None

    def GetObjectVersionAndPropertiesOfMultipleObjects(self, request, context):  # noqa: N802
        f = self.f
        f.check(context, "GetObjectVersionAndPropertiesOfMultipleObjects")
        if not request.latest_versions:
            f.fail(context, E_INVALIDARG, "The parameter is incorrect.")
        keys = [(ov.obj_id.type, ov.obj_id.item_id.internal_id) for ov in request.obj_vers]
        if len(set(keys)) != len(keys):
            f.fail(context, E_INVALIDARG, "The parameter is incorrect. (Duplicate objects.)")
        objects, props = [], []
        for ov in request.obj_vers:
            obj = self._get(ov.obj_id)
            if obj is None:
                if not request.allow_missing_object_versions:
                    f.fail(context, E_NOT_FOUND, "Not found.")
                continue
            objects.append(f.version_ex(obj))
            props.append(f.properties(obj))
        return IRPCObjectOperations_pb2.GetObjectVersionAndPropertiesOfMultipleObjectsResponse(
            objects=objects, properties=props
        )

    def GetEffectivePermissions(self, request, context):  # noqa: N802
        f = self.f
        f.check(context, "GetEffectivePermissions")
        if not f.effective_supported:
            context.abort(grpc.StatusCode.UNIMPLEMENTED, "Method not found")
        obj = self._get(request.obj_ver.obj_id)
        if obj is None:
            f.fail(context, E_NOT_FOUND, "Not found.")
        if obj.effective_denied:
            f.fail(context, E_ACCESS_DENIED, "Access denied.")
        if request.obj_ver.version.type != enums_pb2.OBJ_VER_VERSION_TYPE_SPECIFIC:
            f.fail(context, E_NOT_FOUND, "Not found.")
        return IRPCObjectOperations_pb2.GetEffectivePermissionsResponse(
            permissions=[
                structs_pb2.EffectivePermissions(
                    user_id=u,
                    permissions=structs_pb2.ObjectPermissionsForClient(can_user_see=True, can_user_edit=u == 10),
                )
                for u in sorted(obj.readers)
            ]
        )

    def GetSecurityOfMultipleObjects(self, request, context):  # noqa: N802
        self.f.check(context, "GetSecurityOfMultipleObjects")
        acls = []
        for ov in request.obj_vers:
            obj = self._get(ov.obj_id)
            component = structs_pb2.AccessControlListComponent(
                has_named_acl=obj is not None and obj.named_acl is not None,
                named_acl_id=obj.named_acl if obj is not None and obj.named_acl is not None else 0,
            )
            acls.append(structs_pb2.AccessControlList(custom_component=component))
        return IRPCObjectOperations_pb2.GetSecurityOfMultipleObjectsResponse(acls=acls)

    def DownloadFile_Begin(self, request, context):  # noqa: N802
        f = self.f
        f.check(context, "DownloadFile_Begin")
        obj = self._get(request.obj_file_ver.obj_id)
        fv = request.obj_file_ver.file_ver
        file = next((x for x in obj.files if x.id == fv.file_id.internal_id), None) if obj else None
        if file is None or fv.internal_version != file.version:
            f.fail(context, E_NOT_FOUND, f"Not found. (File {fv.file_id.internal_id}-{fv.internal_version} not found.)")
        did = f._next_download
        f._next_download += 1
        data = file.content
        md5 = hashlib.md5(data, usedforsecurity=False).hexdigest() if request.need_checksum else "0" * 32
        if f.corrupt_next_download:
            f.corrupt_next_download = False
            data = data[:-1] + b"?"
        f.downloads[did] = (data, False)
        f.open_downloads.add(did)
        return IRPCObjectOperations_pb2.DownloadFile_BeginResponse(
            download_id=did, file_outline=structs_pb2.FileOutline(size=len(data), md5_checksum=md5)
        )

    def DownloadFile_ReadBlock(self, request, context):  # noqa: N802
        f = self.f
        f.check(context, "DownloadFile_ReadBlock")
        if request.block_size > 4 * 1024 * 1024:
            f.fail(
                context, E_INVALIDARG, "The parameter is incorrect. (Block size exceeded the limit of 4194304 bytes.)"
            )
        if request.download_id not in f.open_downloads:
            f.fail(
                context,
                E_NOT_FOUND,
                f"Not found. (The specified download session {request.download_id} does not exist.)",
            )
        data, _ = f.downloads[request.download_id]
        block = data[request.offset : request.offset + request.block_size]
        if request.offset + len(block) >= len(data):  # lu jusqu'au bout depuis le début : session fermée
            f.open_downloads.discard(request.download_id)
        return IRPCObjectOperations_pb2.DownloadFile_ReadBlockResponse(data=block)

    def DownloadFile_Stop(self, request, context):  # noqa: N802
        self.f.check(context, "DownloadFile_Stop")
        self.f.open_downloads.discard(request.download_id)
        return IRPCObjectOperations_pb2.DownloadFile_StopResponse()
