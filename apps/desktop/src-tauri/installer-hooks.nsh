; L'installateur de Ragoria : ses mots, la mise à jour par-dessus (ADR-0141), et les menus de l'Explorateur (ADR-0095).
; Fichier en UTF-8 avec BOM : NSIS lirait sinon les accents dans la page de code de Windows.

; ——— Installer, ou mettre à jour ———
; Sans ce qui suit, mettre à jour mène à « désinstaller avant d'installer », puis à une case « Supprimer les données de
; l'application » : un clic de trop, et tout ce que Ragoria a lu est perdu. Ici, une version déjà là est remplacée sur
; place : une page d'accueil, l'avancement, et Ragoria se rouvre.
; Ce fichier est lu avant les pages : les deux premières lignes règlent la première d'entre elles, l'accueil.
!define MUI_CUSTOMFUNCTION_GUIINIT RagoriaDebut
!define MUI_PAGE_CUSTOMFUNCTION_LEAVE RagoriaSuivant
!define MUI_WELCOMEPAGE_TITLE "$RagoriaTitre"
!define MUI_WELCOMEPAGE_TEXT "$RagoriaTexte"
Var RagoriaTitre
Var RagoriaTexte
Var RagoriaAvant ; version déjà installée, vide à la première installation

!macro NSIS_HOOK_PREFINISHPAGE
  !define MUI_FINISHPAGE_TITLE "Ragoria est prêt"
  !define MUI_FINISHPAGE_TEXT "$RagoriaTexte"
  !define MUI_FINISHPAGE_RUN_TEXT "Ouvrir Ragoria"
  !define MUI_PAGE_CUSTOMFUNCTION_SHOW RagoriaFin

  Function RagoriaDebut
    ReadRegStr $RagoriaAvant SHCTX "${UNINSTKEY}" "DisplayVersion"
    ${If} $RagoriaAvant == ""
      StrCpy $RagoriaTitre "Installer Ragoria"
      StrCpy $RagoriaTexte "Ragoria retrouve une information dans vos documents et montre la page où elle est écrite.$\r$\n$\r$\nVos fichiers ne sont ni déplacés, ni modifiés.$\r$\n$\r$\nÀ la première ouverture, Ragoria télécharge encore 1,3 Go : gardez la connexion ouverte."
      Return
    ${EndIf}
    nsis_tauri_utils::SemverCompare "${VERSION}" "$RagoriaAvant"
    Pop $R0
    ${If} $R0 = -1
      MessageBox MB_ICONINFORMATION "Ragoria $RagoriaAvant est déjà installé. Il est plus récent que cet installateur (${VERSION}).$\r$\n$\r$\nGardez-le : il a rangé vos documents à sa façon, et une version plus ancienne ne saurait pas les relire."
      Quit
    ${EndIf}
    StrCpy $RagoriaTitre "Mettre Ragoria à jour"
    StrCpy $RagoriaTexte "Cet ordinateur passe de la version $RagoriaAvant à la version ${VERSION}.$\r$\n$\r$\nVos documents, vos conversations et vos réglages restent en place.$\r$\n$\r$\nSi Ragoria est ouvert, il se fermera le temps de la mise à jour."
    ${If} $R0 = 0
      StrCpy $RagoriaTitre "Réparer Ragoria"
      StrCpy $RagoriaTexte "La version ${VERSION} est déjà installée. Ses fichiers vont être remis en état.$\r$\n$\r$\nVos documents, vos conversations et vos réglages restent en place.$\r$\n$\r$\nSi Ragoria est ouvert, il se fermera pendant ce temps."
    ${EndIf}
    StrCpy $UpdateMode 1
  FunctionEnd

  ; « Passif » le temps de passer les pages qui n'ont rien à demander : désinstaller, dossier, menu Démarrer.
  Function RagoriaSuivant
    ${If} $RagoriaAvant != ""
      StrCpy $PassiveMode 1
    ${EndIf}
  FunctionEnd

  ; Une mise à jour garde les raccourcis de la personne : la case « raccourci sur le bureau » n'aurait aucun effet.
  Function RagoriaFin
    ${If} $RagoriaAvant == ""
      Return
    ${EndIf}
    StrCpy $R0 0
    ${Do}
      FindWindow $R0 "#32770" "" $HWNDPARENT $R0
      FindWindow $R1 "Button" "$(createDesktop)" $R0
      ShowWindow $R1 ${SW_HIDE}
    ${LoopUntil} $R0 = 0
  FunctionEnd
!macroend

; Attend qu'un programme de Ragoria soit vraiment arrêté : tant qu'il tourne, son fichier refuse qu'on l'écrive. Au bout
; d'une minute, Windows ferme ceux qui le retiennent, et eux seuls.
!macro RAGORIA_ATTENDRE FICHIER
  !define RAGORIA_ICI ${__LINE__}
  StrCpy $R8 0
  encore_${RAGORIA_ICI}:
  ${If} ${FileExists} "${FICHIER}"
    ClearErrors
    FileOpen $R9 "${FICHIER}" a
    ${IfNot} ${Errors}
      FileClose $R9
    ${ElseIf} $R8 < 120
      IntOp $R8 $R8 + 1
      Sleep 500
      Goto encore_${RAGORIA_ICI}
    ${Else}
      !insertmacro CheckIfAppIsRunning "${FICHIER}" "${PRODUCTNAME}"
    ${EndIf}
  ${EndIf}
  ClearErrors
  !undef RAGORIA_ICI
!macroend

; Ragoria reste souvent ouvert près de l'horloge. Sa fenêtre se ferme d'un coup, mais sa base de données et sa recherche
; mettent quelques secondes à se ranger : copier trop tôt laisserait un mélange de deux versions.
!macro RAGORIA_FERMER
  !insertmacro CheckIfAppIsRunning "$INSTDIR\${MAINBINARYNAME}.exe" "${PRODUCTNAME}"
  DetailPrint "Fermeture de Ragoria…"
  !insertmacro RAGORIA_ATTENDRE "$INSTDIR\${MAINBINARYNAME}.exe"
  !insertmacro RAGORIA_ATTENDRE "$INSTDIR\backend\python\python.exe"
  !insertmacro RAGORIA_ATTENDRE "$INSTDIR\backend\pgsql\bin\postgres.exe"
  !insertmacro RAGORIA_ATTENDRE "$INSTDIR\backend\qdrant\qdrant.exe"
!macroend

!macro NSIS_HOOK_PREINSTALL
  ${If} $RagoriaAvant != ""
    StrCpy $PassiveMode 0 ; la dernière page revient : « Ouvrir Ragoria »
    StrCpy $RagoriaTexte "Il est à jour, avec tout ce qu'il contenait. Cliquez sur Fermer pour l'ouvrir."
  ${Else}
    StrCpy $RagoriaTexte "Cliquez sur Fermer pour l'ouvrir. La première préparation prend une vingtaine de minutes ; une coupure de connexion ne fait pas tout recommencer."
  ${EndIf}
  !insertmacro RAGORIA_FERMER
!macroend

; ——— L'Explorateur de Windows ———
; Clic droit sur un document ou un dossier, et « Envoyer vers ». Aucun programme par défaut n'est changé : Ragoria
; s'ajoute aux menus, il ne remplace rien.

!macro RAGORIA_VERBE CLE TEXTE
  WriteRegStr SHCTX "Software\Classes\${CLE}\shell\Ragoria" "MUIVerb" "${TEXTE}"
  WriteRegStr SHCTX "Software\Classes\${CLE}\shell\Ragoria" "Icon" "$\"$INSTDIR\${MAINBINARYNAME}.exe$\",0"
  WriteRegStr SHCTX "Software\Classes\${CLE}\shell\Ragoria" "MultiSelectModel" "Document"
  WriteRegStr SHCTX "Software\Classes\${CLE}\shell\Ragoria\command" "" "$\"$INSTDIR\${MAINBINARYNAME}.exe$\" $\"%1$\""
!macroend

!macro RAGORIA_OUBLI CLE
  DeleteRegKey SHCTX "Software\Classes\${CLE}\shell\Ragoria"
  DeleteRegKey /ifempty SHCTX "Software\Classes\${CLE}\shell"
  DeleteRegKey /ifempty SHCTX "Software\Classes\${CLE}"
!macroend

; Formats que Ragoria sait lire (même liste que le connecteur de dossiers, vérifiée par un test).
!macro RAGORIA_FORMATS ACTION
  !insertmacro ${ACTION} "SystemFileAssociations\.pdf"
  !insertmacro ${ACTION} "SystemFileAssociations\.docx"
  !insertmacro ${ACTION} "SystemFileAssociations\.doc"
  !insertmacro ${ACTION} "SystemFileAssociations\.xlsx"
  !insertmacro ${ACTION} "SystemFileAssociations\.xls"
  !insertmacro ${ACTION} "SystemFileAssociations\.pptx"
  !insertmacro ${ACTION} "SystemFileAssociations\.ppt"
  !insertmacro ${ACTION} "SystemFileAssociations\.txt"
  !insertmacro ${ACTION} "SystemFileAssociations\.csv"
  !insertmacro ${ACTION} "SystemFileAssociations\.rtf"
  !insertmacro ${ACTION} "SystemFileAssociations\.html"
  !insertmacro ${ACTION} "SystemFileAssociations\.htm"
  !insertmacro ${ACTION} "SystemFileAssociations\.png"
  !insertmacro ${ACTION} "SystemFileAssociations\.jpg"
  !insertmacro ${ACTION} "SystemFileAssociations\.jpeg"
  !insertmacro ${ACTION} "SystemFileAssociations\.tif"
  !insertmacro ${ACTION} "SystemFileAssociations\.tiff"
  !insertmacro ${ACTION} "SystemFileAssociations\.odt"
  !insertmacro ${ACTION} "SystemFileAssociations\.ods"
  !insertmacro ${ACTION} "SystemFileAssociations\.odp"
  !insertmacro ${ACTION} "SystemFileAssociations\.eml"
  !insertmacro ${ACTION} "SystemFileAssociations\.md"
!macroend

!macro RAGORIA_VERBE_DOCUMENT CLE
  !insertmacro RAGORIA_VERBE "${CLE}" "Demander à Ragoria"
!macroend

!macro NSIS_HOOK_POSTINSTALL
  SetAutoClose true ; sans un « Suivant » de plus pour arriver à la dernière page
  !insertmacro RAGORIA_FORMATS RAGORIA_VERBE_DOCUMENT
  !insertmacro RAGORIA_VERBE "Directory" "Lire ce dossier avec Ragoria"
  CreateShortcut "$SENDTO\${PRODUCTNAME}.lnk" "$INSTDIR\${MAINBINARYNAME}.exe"
  ; L'Explorateur relit ses menus sans attendre la prochaine session (SHCNE_ASSOCCHANGED).
  System::Call 'shell32::SHChangeNotify(i 0x08000000, i 0, p 0, p 0)'
!macroend

!macro NSIS_HOOK_PREUNINSTALL
  !insertmacro RAGORIA_FERMER
  !insertmacro RAGORIA_FORMATS RAGORIA_OUBLI
  !insertmacro RAGORIA_OUBLI "Directory"
  Delete "$SENDTO\${PRODUCTNAME}.lnk"
  System::Call 'shell32::SHChangeNotify(i 0x08000000, i 0, p 0, p 0)'
!macroend
