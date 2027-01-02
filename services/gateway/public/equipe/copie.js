// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// La copie de sécurité, dans les réglages de l'équipe (ADR-0149). La faire : une phrase de sept mots tirée par le téléphone,
// recopiée depuis un papier, puis un fichier à ranger ailleurs. La vérifier : le fichier s'ouvre ici même, sans rien envoyer.
(function () {
  "use strict";
  // 256 mots courts, sans accent, que l'on ne confond pas : sept mots valent 56 bits tirés au hasard.
  var MOTS = ("abeille abricot acajou acier agenda aigle alarme album amande ananas anneau arbre arche argent argile armoire atlas avion avocat badge balai balance baleine ballon bambou banane barque bateau beurre bijou biscuit bocal bonnet bordure bottes bougie bouton branche brique brosse bureau cabane cacao cactus cadran cahier calepin camion canard capuche carafe carnet carotte cascade casque cerceau cerise chaise chapeau charbon chemin cheval cigale cigogne cirque citron clavier cloche clou coffre colline colombe compas corail corbeau corde coton couloir couronne crabe crayon cuisine cuivre cuvette cygne datte dauphin diamant dindon domino dragon drapeau enclume encre escargot espace fanion farine faucon fauteuil fenouil ferme feuille ficelle figue flamme fleur flocon fontaine fourmi fromage fusain garage gazelle gilet girafe glacier goyave graine grillon guitare hamac haricot herbe hibou horloge igname image indigo insecte iris ivoire jardin jasmin jungle kiwi klaxon lagune laine lampe lanterne lapin lavande lentille licorne limace lion livre loupe lune machine magasin maison mangue manioc manteau melon menthe miel miroir montagne montre moteur moulin muscade musique navette navire neige noix nuage olive ombre orange oreiller orteil oursin outil palmier papaye papier parasol parfum pastille patate pendule perle piano pierre pigeon pilon piment pinceau pirogue pivoine plage planche plume poche poisson poivre pomme portail potager poulie prairie prune puits pyramide quartz radeau radis raisin raquette rivage rocher rosier ruban ruche sable safran salade sandale savane savon serpent sifflet singe soleil sorbet statue sucre tabouret talon tambour tapis tasse tomate tonneau tortue tracteur trident truelle tulipe tunnel valise vanille vapeur velours vernis violon virgule volcan voyage wagon zeste").split(" ");
  function phrase() { var n = crypto.getRandomValues(new Uint8Array(7)); return Array.prototype.map.call(n, function (i) { return MOTS[i]; }).join(" "); }
  /** La même règle que le serveur (sceau.js) : accents, majuscules et séparateurs ne comptent pas. */
  function normale(t) { return String(t).normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().replace(/[^a-z0-9]+/g, " ").trim(); }
  function brut(t) { var b = atob(t.replace(/-/g, "+").replace(/_/g, "/")), o = new Uint8Array(b.length); for (var i = 0; i < b.length; i++) o[i] = b.charCodeAt(i); return o; }

  /** Ouvre une partie de la copie sur cet appareil. Lève si la phrase n'est pas la bonne. */
  function ouvrir(p, mots) {
    return crypto.subtle.importKey("raw", new TextEncoder().encode(normale(mots)), "PBKDF2", false, ["deriveKey"]).then(function (k) {
      return crypto.subtle.deriveKey({ name: "PBKDF2", hash: "SHA-256", salt: brut(p.sel), iterations: p.tours }, k, { name: "AES-GCM", length: 256 }, false, ["decrypt"]);
    }).then(function (k) {
      return crypto.subtle.decrypt({ name: "AES-GCM", iv: brut(p.iv) }, k, brut(p.contenu));
    }).then(function (clair) {
      return new Response(new Blob([clair]).stream().pipeThrough(new DecompressionStream("gzip"))).json();
    });
  }

  var SORTES = [["prospects/", "visiteur", "visiteurs"], ["boutique/commandes/", "commande", "commandes"], ["demandes/", "demande d’aide", "demandes d’aide"], ["postes/", "poste", "postes"]];
  function compte(n, un, plusieurs) { return n + " " + (n > 1 ? plusieurs : un); }
  function enListe(l) { return l.length < 2 ? l.join("") : l.slice(0, -1).join(", ") + " et " + l[l.length - 1]; }
  function resume(fiches) {
    var l = SORTES.map(function (s) { var n = fiches.filter(function (f) { return f.cle.indexOf(s[0]) === 0; }).length; return n && compte(n, s[1], s[2]); }).filter(Boolean);
    return enListe(l.concat(fiches.some(function (f) { return f.cle === "boutique/cle-licence"; }) ? "la clé qui signe vos licences" : []));
  }
  function attente(a) {
    return enListe([a.visiteurs && compte(a.visiteurs, "visiteur", "visiteurs"), a.commandes && compte(a.commandes, "commande", "commandes"), a.demandes && compte(a.demandes, "demande d’aide", "demandes d’aide"), a.cle && "la clé qui signe vos licences"].filter(Boolean));
  }

  /** `o` : ce que la page de l'équipe prête (txt, appeler, dire, echec, date, il_y_a, confirmer). */
  window.RagoriaCopie = function (zone, o) {
    function $(s) { return zone.querySelector(s); }
    var etat = { derniere: null };
    function dessiner(e, suite) {
      etat = e;
      var d = etat.derniere, a = attente(etat.attente);
      zone.innerHTML = "<h2>Copie de sécurité</h2>" +
        "<p><b>" + (d ? "Dernière copie : " + o.date(d.date) + ", " + o.il_y_a(d.date) + "." : "Aucune copie pour le moment.") + "</b><br>" +
        (a ? (d ? "Depuis : " : "Si le stockage en ligne disparaissait, vous perdriez ") + o.txt(a) + "." : "Rien de nouveau depuis.") + "</p>" +
        '<div class="rang"><button type="button" class="b' + (a ? " plein" : "") + '" data-faire>Faire une copie</button><button type="button" class="b" data-verifier>Vérifier une copie</button></div>' +
        '<div data-suite></div><p class="aide">N’y sont pas : les clés des fournisseurs d’IA, à recréer chez eux, et les pages partagées par vos clients.</p>';
      $("[data-faire]").addEventListener("click", function () { if (d) connue(); else neuve(false); });
      $("[data-verifier]").addEventListener("click", verifier);
      if (suite) $("[data-suite]").innerHTML = suite;
    }
    function relire(suite) { return o.appeler("copie").then(function (e) { dessiner(e, suite); }); }

    /** La première fois, ou quand la phrase est perdue : sept mots, à écrire sur papier puis à recopier. */
    function neuve(perdue) {
      var mots = phrase(), s = $("[data-suite]");
      s.innerHTML = '<form><p class="etape"><b>1. Écrivez cette phrase sur un papier</b></p><p class="phrase" translate="no">' + mots + '</p><p class="aide">Gardez ce papier loin de votre téléphone. Sans la phrase, la copie ne s’ouvre pas, et personne ne peut la retrouver.' + (perdue ? " Vos anciennes copies resteront fermées." : "") + '</p><label class="champ"><span>2. Recopiez-la depuis le papier</span><input name="p" autocomplete="off" autocapitalize="none" spellcheck="false" required></label><button class="b plein">3. Faire la copie</button></form>';
      envoyer(s, function (t) { if (normale(t) !== mots) { o.dire("Ce n’est pas la même phrase. Vérifiez votre papier."); return null; } return { phrase: mots, nouvelle: true }; });
    }
    function connue() {
      var s = $("[data-suite]");
      s.innerHTML = '<form><label class="champ"><span>Votre phrase secrète</span><input name="p" autocomplete="off" autocapitalize="none" spellcheck="false" required></label><div class="rang"><button class="b plein">Faire la copie</button><button type="button" class="b" data-perdue>Je l’ai perdue</button></div></form>';
      $("[data-perdue]").addEventListener("click", function () { neuve(true); });
      envoyer(s, function (t) { return { phrase: t }; });
    }
    function envoyer(s, lire) {
      var f = s.querySelector("form");
      f.p.focus();
      f.addEventListener("submit", function (e) {
        e.preventDefault();
        var corps = lire(f.p.value), b = f.querySelector(".plein");
        if (!corps) { f.p.select(); return; }
        o.dire(""); b.disabled = true; b.textContent = "Copie en cours…";
        corps.geste = "copier";
        o.appeler("copie", corps).then(function (r) {
          // « .txt » : le téléphone accepte de l'envoyer à Drive, à une messagerie, à une clé USB.
          var fichier = new File([JSON.stringify(r.copie)], r.nom, { type: "text/plain" });
          var dit = '<div class="fait"><p><b>Copie prête : ' + compte(r.fiches, "fiche", "fiches") + '.</b><br>Rangez-la ailleurs que sur ce téléphone. Le fichier est illisible sans votre phrase.' + (etat.derniere ? " Il remplace le précédent, que vous pouvez effacer." : "") + '</p><div class="rang"></div></div>';
          return relire(dit).then(function () {
            var rang = $(".fait .rang"), lien = document.createElement("a"), adresse = URL.createObjectURL(fichier);
            if (navigator.canShare && navigator.canShare({ files: [fichier] })) {
              var p = document.createElement("button");
              p.type = "button"; p.className = "b or"; p.textContent = "Envoyer vers Drive, un courriel…";
              p.addEventListener("click", function () { navigator.share({ files: [fichier], title: r.nom }).catch(function () { /* partage refermé */ }); });
              rang.appendChild(p);
            }
            lien.className = "b"; lien.href = adresse; lien.download = r.nom; lien.textContent = "Enregistrer le fichier";
            rang.appendChild(lien);
            $(".fait").scrollIntoView({ block: "nearest" });
          });
        }).catch(function (x) { o.echec(x); b.disabled = false; b.textContent = "Faire la copie"; f.p.select(); });
      });
    }

    /** Une copie jamais ouverte n'est qu'un espoir : on l'ouvre ici, sans l'envoyer. */
    function verifier() {
      var s = $("[data-suite]");
      s.innerHTML = '<form><label class="champ"><span>Le fichier de la copie</span><input type="file" name="f" accept=".txt,text/plain,.json" required></label><label class="champ"><span>Votre phrase secrète</span><input name="p" autocomplete="off" autocapitalize="none" spellcheck="false" required></label><button class="b plein">Ouvrir la copie</button></form><div data-dit></div>';
      var f = s.querySelector("form");
      f.addEventListener("submit", function (e) {
        e.preventDefault();
        var b = f.querySelector(".plein"), dit = s.querySelector("[data-dit]"), copie;
        o.dire(""); b.disabled = true; dit.innerHTML = "";
        f.f.files[0].text().then(function (t) {
          copie = JSON.parse(t);
          if (!copie.parties || !copie.parties.site || !copie.parties.passerelle) throw new SyntaxError("autre fichier");
          return Promise.all([ouvrir(copie.parties.site, f.p.value), ouvrir(copie.parties.passerelle, f.p.value)]);
        }).then(function (r) {
          dit.innerHTML = '<div class="fait"><p><b>Cette copie s’ouvre.</b><br>Elle est du ' + o.date(copie.date) + " et contient " + o.txt(resume(r[0].fiches.concat(r[1].fiches)) || "aucune fiche") + '.</p><div class="rang"><button type="button" class="b" data-remettre>Remettre ce qui manque</button></div><p class="aide">Ce qui existe encore ne change pas.</p></div>';
          dit.querySelector("[data-remettre]").addEventListener("click", function () {
            var r2 = this;
            o.confirmer(r2, "Remettre maintenant ?", function () {
              r2.disabled = true;
              o.appeler("copie", { geste: "remettre", phrase: f.p.value, copie: copie }).then(function (x) {
                return relire('<div class="fait"><p><b>' + (x.remises ? compte(x.remises, "fiche remise", "fiches remises") + "." : "Rien ne manquait.") + "</b>" + (x.remises ? "<br>Si une personne a demandé l’effacement de ses informations depuis le " + o.date(x.date) + ", effacez-les de nouveau." : "") + "</p></div>");
              }).catch(function (y) { o.echec(y); r2.disabled = false; });
            });
          });
        }).catch(function (x) { o.dire(x instanceof SyntaxError ? "Ce fichier n’est pas une copie de Ragoria." : "La phrase n’ouvre pas cette copie."); }).then(function () { b.disabled = false; });
      });
    }

    relire().catch(function (x) { if (x.message !== "connexion") zone.innerHTML = '<h2>Copie de sécurité</h2><p class="aide">' + o.txt(x.message) + "</p>"; });
  };
})();
