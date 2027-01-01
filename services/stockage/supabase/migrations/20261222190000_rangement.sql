-- © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
-- Stockage en ligne d'Archivexa (ADR-0102) : compteurs de la passerelle, pages partagées (chiffrées par Ragoria),
-- fiches du site. Un seul tableau « clé → valeur », hors de l'API publique de Supabase : le schéma « rangement » n'y est
-- pas exposé, aucun rôle public n'y a de droit, et la sécurité par ligne est active sans aucune règle (tout est refusé).
-- Seule la fonction « stockage » (services/stockage) y entre, après avoir vérifié l'identité signée par Vercel.

create schema rangement;
revoke all on schema rangement from public;

create table rangement.fiches (
  espace  text not null check (espace in ('site', 'passerelle')),
  cle     text collate "C" not null check (length(cle) between 1 and 300),
  valeur  jsonb not null,
  octets  integer not null,
  cree    timestamptz not null default now(),
  modifie timestamptz not null default now(),
  fin     timestamptz,           -- passé ce moment, la valeur n'est plus rendue, puis elle est effacée
  ensuite jsonb,                 -- ce qui prend sa place après la fin (« ce lien a pris fin »), gardé un an
  primary key (espace, cle)
);
create index fiches_fin on rangement.fiches (fin) where fin is not null;
alter table rangement.fiches enable row level security;

create table rangement.mesures (
  mois   text primary key,       -- AAAA-MM
  octets bigint not null         -- contenus lus dans le mois (grosses fiches seulement)
);
alter table rangement.mesures enable row level security;

-- Nos plafonds, en dessous de ceux de l'offre gratuite de Supabase (base de 500 Mo, puis lecture seule ; 5 Go envoyés
-- par mois). Au-delà, seules les grosses fiches sont refusées : les compteurs et les formulaires continuent.
create function rangement.plafonds(out base bigint, out lecture bigint, out grosse integer)
language sql immutable set search_path = '' as $$ select 400::bigint * 1024 * 1024, 4000000000::bigint, 10000 $$;

create function rangement.sortir(p_octets bigint) returns boolean
language plpgsql volatile set search_path = '' as $$
declare
  m text := to_char(now() at time zone 'UTC', 'YYYY-MM');
begin
  if p_octets <= (rangement.plafonds()).grosse then return true; end if;
  if coalesce((select octets from rangement.mesures where mois = m), 0) + p_octets > (rangement.plafonds()).lecture then
    return false;
  end if;
  insert into rangement.mesures as x (mois, octets) values (m, p_octets)
    on conflict (mois) do update set octets = x.octets + excluded.octets;
  return true;
end $$;

-- Ce qui a pris fin est effacé ; une fiche qui a une suite la reçoit (le contenu d'une page partagée disparaît, il ne
-- reste que « fin »).
create function rangement.menage() returns integer
language plpgsql volatile set search_path = '' as $$
declare
  n integer; total integer;
begin
  update rangement.fiches set valeur = ensuite, octets = octet_length(ensuite::text), ensuite = null, modifie = now(),
    fin = now() + interval '1 year' where fin <= now() and ensuite is not null;
  get diagnostics total = row_count;
  delete from rangement.fiches where fin <= now();
  get diagnostics n = row_count;
  delete from rangement.mesures where mois < to_char(now() - interval '1 year', 'YYYY-MM');
  return total + n;
end $$;

-- Une liste d'opérations, une liste de réponses, dans l'ordre et d'un seul tenant (tout ou rien).
create function rangement.traiter(p_espace text, p_operations jsonb) returns jsonb
language plpgsql volatile set search_path = '' as $$
declare
  op jsonb;
  reponses jsonb := '[]';
  rep jsonb;
  f rangement.fiches;
  c text;
  v jsonb;
  t integer;
  quand timestamptz;
  liste jsonb;
  suite text;
begin
  if p_espace is null or jsonb_typeof(p_operations) is distinct from 'array' or jsonb_array_length(p_operations) > 60 then
    raise exception 'operations' using errcode = '22023';
  end if;
  for op in select value from jsonb_array_elements(p_operations) with ordinality order by ordinality loop
    c := op->>'cle';
    quand := to_timestamp((op->>'fin')::double precision);
    rep := '{}';
    case op->>'op'
    when 'lire' then
      select * into f from rangement.fiches where espace = p_espace and cle = c;
      if not found then rep := '{"valeur": null}';
      elsif f.fin <= now() then rep := jsonb_build_object('valeur', f.ensuite);
      elsif not rangement.sortir(f.octets) then rep := '{"plein": true}';
      else rep := jsonb_build_object('valeur', f.valeur);
      end if;

    when 'ecrire' then
      v := op->'valeur';
      t := octet_length(v::text);
      if t > (rangement.plafonds()).grosse and pg_database_size(current_database()) > (rangement.plafonds()).base then
        rep := '{"plein": true}';
      else
        if (op->>'neuf')::boolean then
          delete from rangement.fiches where espace = p_espace and cle = c and fin <= now();
          insert into rangement.fiches (espace, cle, valeur, octets, fin, ensuite)
            values (p_espace, c, v, t, quand, op->'ensuite') on conflict do nothing;
          rep := jsonb_build_object('ecrit', found);
        else
          insert into rangement.fiches (espace, cle, valeur, octets, fin, ensuite)
            values (p_espace, c, v, t, quand, op->'ensuite')
            on conflict (espace, cle) do update set valeur = excluded.valeur, octets = excluded.octets,
              fin = excluded.fin, ensuite = excluded.ensuite, modifie = now();
          rep := '{"ecrit": true}';
        end if;
      end if;
      if random() < 0.01 then perform rangement.menage(); end if;

    when 'ajouter' then
      -- Compteur exact même si deux demandes arrivent ensemble ; un compteur terminé repart de zéro.
      insert into rangement.fiches as x (espace, cle, valeur, octets, fin) values (p_espace, c, '1', 1, quand)
        on conflict (espace, cle) do update set modifie = now(), fin = excluded.fin, ensuite = null, valeur = case
          when x.fin <= now() or jsonb_typeof(x.valeur) <> 'number' then '1' else to_jsonb(x.valeur::text::bigint + 1) end
        returning valeur into v;
      rep := jsonb_build_object('valeur', v);

    when 'lister' then
      -- Valeurs comprises, par lots : au plus 500 fiches et environ 2 Mo.
      select jsonb_agg(jsonb_build_object('cle', x.cle, 'valeur', x.valeur) order by x.cle), max(x.cle), sum(x.octets)
        into liste, suite, t
        from (select y.*, sum(y.octets) over (order by y.cle) as cumul from (
                select g.cle, g.valeur, g.octets from rangement.fiches g
                 where g.espace = p_espace and g.cle ^@ (op->>'prefixe') and g.cle > coalesce(op->>'apres', '')
                   and (g.fin is null or g.fin > now())
                 order by g.cle limit 500) y) x
       where x.cumul - x.octets < 2000000;
      if not rangement.sortir(coalesce(t, 0)) then rep := '{"plein": true}';
      else
        rep := jsonb_build_object('fiches', coalesce(liste, '[]'), 'suite', case when exists (
          select 1 from rangement.fiches g where g.espace = p_espace and g.cle ^@ (op->>'prefixe') and g.cle > suite
             and (g.fin is null or g.fin > now())) then suite end);
      end if;

    when 'effacer' then
      delete from rangement.fiches where espace = p_espace and cle = c;
      rep := jsonb_build_object('efface', found);

    when 'menage' then
      rep := jsonb_build_object('effaces', rangement.menage());

    when 'etat' then
      rep := jsonb_build_object(
        'octets', pg_database_size(current_database()), 'plafond', (rangement.plafonds()).base,
        'lus', coalesce((select octets from rangement.mesures where mois = to_char(now() at time zone 'UTC', 'YYYY-MM')), 0),
        'plafond_lus', (rangement.plafonds()).lecture,
        'pages', (select count(*) from rangement.fiches where espace = p_espace and cle ^@ 'partages/' and valeur ? 'contenu' and fin > now()));

    else
      raise exception 'operation inconnue' using errcode = '22023';
    end case;
    reponses := reponses || jsonb_build_array(rep);
  end loop;
  return reponses;
end $$;

-- PostgreSQL donne d'office le droit d'exécuter une fonction à tous : on le retire.
revoke all on all functions in schema rangement from public;
