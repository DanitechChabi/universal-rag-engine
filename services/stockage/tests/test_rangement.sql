-- © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
-- Essais du stockage en ligne (ADR-0102). Lancé par test_rangement.sh sur une base neuve.
\set ON_ERROR_STOP 1
create function pg_temp.un(espace text, operation text) returns jsonb language sql as
  $$ select rangement.traiter(espace, jsonb_build_array(operation::jsonb))->0 $$;
create function pg_temp.verifier(quoi text, obtenu anyelement, attendu anyelement) returns text language plpgsql as $$
begin
  if obtenu is distinct from attendu then raise exception 'ECHEC % : obtenu %, attendu %', quoi, obtenu, attendu; end if;
  return 'OK  ' || quoi;
end $$;

-- Lire, écrire, remplacer
select pg_temp.verifier('fiche absente', pg_temp.un('site', '{"op":"lire","cle":"a"}'), '{"valeur": null}'::jsonb);
select pg_temp.verifier('écriture', pg_temp.un('site', '{"op":"ecrire","cle":"a","valeur":{"x":1}}'), '{"ecrit": true}'::jsonb);
select pg_temp.verifier('lecture', pg_temp.un('site', '{"op":"lire","cle":"a"}'), '{"valeur": {"x": 1}}'::jsonb);
select pg_temp.verifier('les deux espaces ne se voient pas', pg_temp.un('passerelle', '{"op":"lire","cle":"a"}'), '{"valeur": null}'::jsonb);
select pg_temp.verifier('une clé tirée une fois ne se remplace pas', pg_temp.un('site', '{"op":"ecrire","cle":"a","valeur":2,"neuf":true}'), '{"ecrit": false}'::jsonb);
select pg_temp.verifier('elle est restée', pg_temp.un('site', '{"op":"lire","cle":"a"}')->'valeur', '{"x": 1}'::jsonb);
select pg_temp.verifier('remplacement voulu', pg_temp.un('site', '{"op":"ecrire","cle":"a","valeur":"b"}'), '{"ecrit": true}'::jsonb);
select pg_temp.verifier('effacement', pg_temp.un('site', '{"op":"effacer","cle":"a"}'), '{"efface": true}'::jsonb);

-- Compteurs
select pg_temp.verifier('compteur', rangement.traiter('passerelle', '[{"op":"ajouter","cle":"q","fin":4102444800},{"op":"ajouter","cle":"q","fin":4102444800},{"op":"lire","cle":"q"}]'),
  '[{"valeur": 1}, {"valeur": 2}, {"valeur": 2}]'::jsonb);
select pg_temp.un('passerelle', '{"op":"ecrire","cle":"vieux","valeur":7,"fin":1000}');
select pg_temp.verifier('un compteur terminé vaut zéro', pg_temp.un('passerelle', '{"op":"lire","cle":"vieux"}')->'valeur', 'null'::jsonb);
select pg_temp.verifier('puis repart de un', pg_temp.un('passerelle', '{"op":"ajouter","cle":"vieux","fin":4102444800}')->'valeur', '1'::jsonb);

-- Fin d'une page partagée : le contenu disparaît, la raison reste
select pg_temp.un('passerelle', '{"op":"ecrire","cle":"partages/p","valeur":{"contenu":"secret"},"fin":1000,"ensuite":{"arret":"fin"}}');
select pg_temp.verifier('après la fin, le contenu n''est plus rendu', pg_temp.un('passerelle', '{"op":"lire","cle":"partages/p"}')->'valeur', '{"arret": "fin"}'::jsonb);
-- Une écriture sur cent lance le ménage : on le fait d'abord, puis on range sans passer par « ecrire », pour un compte exact.
select pg_temp.un('passerelle', '{"op":"menage"}');
insert into rangement.fiches (espace, cle, valeur, octets, fin, ensuite) values
  ('passerelle', 'perime', '1', 1, to_timestamp(1000), null),
  ('passerelle', 'partages/r', '{"contenu":"secret"}', 20, to_timestamp(1000), '{"arret":"fin"}');
select pg_temp.verifier('ménage', pg_temp.un('passerelle', '{"op":"menage"}'), '{"effaces": 2}'::jsonb);
select pg_temp.verifier('contenu effacé pour de bon', (select count(*) from rangement.fiches where valeur::text like '%secret%'), 0::bigint);
select pg_temp.verifier('raison gardée', pg_temp.un('passerelle', '{"op":"lire","cle":"partages/p"}')->'valeur', '{"arret": "fin"}'::jsonb);
select pg_temp.verifier('fiche périmée partie', (select count(*) from rangement.fiches where cle = 'perime'), 0::bigint);
select pg_temp.verifier('ménage sans objet', pg_temp.un('passerelle', '{"op":"menage"}'), '{"effaces": 0}'::jsonb);

-- Listes par lots
insert into rangement.fiches (espace, cle, valeur, octets) select 'site', 'prospects/' || lpad(i::text, 4, '0'), to_jsonb(i), 4 from generate_series(1, 1201) i;
insert into rangement.fiches (espace, cle, valeur, octets) values ('site', 'prospectz', '0', 1), ('passerelle', 'prospects/x', '0', 1);
select pg_temp.verifier('premier lot', jsonb_array_length(pg_temp.un('site', '{"op":"lister","prefixe":"prospects/"}')->'fiches'), 500);
select pg_temp.verifier('suite', pg_temp.un('site', '{"op":"lister","prefixe":"prospects/"}')->>'suite', 'prospects/0500');
select pg_temp.verifier('dernier lot', jsonb_array_length(pg_temp.un('site', '{"op":"lister","prefixe":"prospects/","apres":"prospects/1000"}')->'fiches'), 201);
select pg_temp.verifier('plus de suite', pg_temp.un('site', '{"op":"lister","prefixe":"prospects/","apres":"prospects/1000"}')->'suite', 'null'::jsonb);
select pg_temp.verifier('liste vide', pg_temp.un('site', '{"op":"lister","prefixe":"rien/"}'), '{"fiches": [], "suite": null}'::jsonb);
insert into rangement.fiches (espace, cle, valeur, octets) select 'site', 'gros/' || i, to_jsonb(i), 900000 from generate_series(1, 6) i;
select pg_temp.verifier('un lot reste léger', jsonb_array_length(pg_temp.un('site', '{"op":"lister","prefixe":"gros/"}')->'fiches'), 3);

-- Plafond de lecture du mois : les grosses fiches attendent, les compteurs continuent
select pg_temp.un('passerelle', jsonb_build_object('op', 'ecrire', 'cle', 'partages/g', 'valeur', repeat('x', 20000))::text);
select pg_temp.verifier('grosse fiche lue', pg_temp.un('passerelle', '{"op":"lire","cle":"partages/g"}') ? 'valeur', true);
select pg_temp.verifier('lecture comptée', (pg_temp.un('passerelle', '{"op":"etat"}')->>'lus')::bigint >= 20002, true);
update rangement.mesures set octets = 3999999999;
select pg_temp.verifier('plafond du mois', pg_temp.un('passerelle', '{"op":"lire","cle":"partages/g"}'), '{"plein": true}'::jsonb);
select pg_temp.verifier('compteur toujours lu', pg_temp.un('passerelle', '{"op":"lire","cle":"q"}')->'valeur', '2'::jsonb);

-- Refus
do $$ begin perform rangement.traiter('site', '[{"op":"drop"}]'); raise exception 'accepte'; exception when invalid_parameter_value then raise notice 'OK  opération inconnue refusée'; end $$;
do $$ begin perform rangement.traiter('autre', '[{"op":"ecrire","cle":"a","valeur":1}]'); raise exception 'accepte'; exception when check_violation then raise notice 'OK  espace inconnu refusé'; end $$;
do $$ begin perform rangement.traiter('site', '{}'); raise exception 'accepte'; exception when invalid_parameter_value then raise notice 'OK  demande mal formée refusée'; end $$;

-- Rôles publics de Supabase : aucun accès, ni au tableau ni aux fonctions
create role essai_anon;
set role essai_anon;
do $$ begin perform 1 from rangement.fiches; raise exception 'accepte'; exception when insufficient_privilege then raise notice 'OK  lecture directe refusée'; end $$;
do $$ begin perform rangement.traiter('site', '[]'); raise exception 'accepte'; exception when insufficient_privilege then raise notice 'OK  fonction refusée'; end $$;
reset role;
select pg_temp.verifier('fonction fermée à tous', has_function_privilege('essai_anon', 'rangement.traiter(text, jsonb)', 'execute'), false);
drop role essai_anon;
