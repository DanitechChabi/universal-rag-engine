// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
/* Essai sans inscription, version anglaise : mêmes métiers et mêmes documents fictifs que essai-fr.js (ADR-0123).
   « c » : idées que la question doit contenir (un mot de chaque groupe suffit) ; « b » : mots qui départagent deux
   réponses proches ; « src » : document, page, passages à surligner. */
window.RAGORIA_ESSAI = {
  langue: "en",
  metiers: [
    {
      id: "archives", nom: "Archives", ico: "i-box", lieu: "Archives of the town of Rivemar", profil: "Archiviste ou documentaliste",
      page: "/en/archivistes/", lien: "Ragoria for archivists",
      docs: {
        pv: {
          t: "Contract award report", s: "Scan from 1998", f: "8A_Award_report_19980312.pdf", n: 4, g: "scan",
          p: { 2: [
            ["h", "Purpose of the contract"],
            ["p", "a", "Construction of an eight-room health centre in the Zongo district, with a fence and a caretaker’s house."],
            ["h", "Bids received"],
            ["p", "b", "Five companies submitted a bid before the deadline of 27 February 1998. A sixth bid arrived late and was not opened."],
            ["h", "Decision"],
            ["p", "c", "The committee awards the contract to Sèdjro Bâtiment, for an amount of 18,450,000 FCFA."],
            ["p", "d", "The works will last seven months from the start order."],
            ["p", "e", "Done at Rivemar, on 12 March 1998."]
          ] }
        },
        bord: {
          t: "Transfer list", s: "Technical department, 2019", f: "Transfer_list_20190614.pdf", n: 3, g: "tableau",
          p: { 1: [
            ["h", "Transfer no. 2019-04"],
            ["p", "a", "Transferring department: technical department. Date of transfer: 14 June 2019."],
            ["p", "b", "Twelve boxes, or 1.2 linear metres. Covering dates: 1994-2006."],
            ["t", ["Box", "Reference", "Content", "Location"], [
              ["r4", "4", "8A2.2.4", "Bus station contract, 1996", "Room 2, bay 5"],
              ["r5", "5", "8A2.2.5", "Health centre contract, 1998", "Room 2, bay 5"],
              ["r6", "6", "8A2.2.6", "Repairs to three schools, 1999", "Room 2, bay 6"]
            ]]
          ] }
        },
        tg: {
          t: "Retention schedule", s: "Excel, version 2", f: "Retention_schedule_V02.xlsx", n: 1, g: "tableau",
          p: { 1: [
            ["t", ["Type of record", "Retention period", "Final action"], [
              ["m", "Public contract files", "10 years after final acceptance", "Keep"],
              ["o", "Purchase orders", "10 years", "Dispose"],
              ["k", "Ordinary mail", "2 years", "Dispose"]
            ]],
            ["p", "v", "No disposal without a signed disposal list."]
          ] }
        }
      },
      faits: [
        { s: 1, q: "Who won the health centre contract?",
          c: [["won", "win", "winner", "award", "awarded", "obtained", "got", "company", "contractor", "price", "amount", "cost", "paid", "pay", "built", "build", "who", "much"], ["health", "centre", "center", "contract", "clinic", "works", "sedjro"]],
          b: ["health", "centre", "price", "won", "company", "amount", "awarded", "cost"],
          r: "**Sèdjro Bâtiment**, for **18,450,000 FCFA**. The committee decided on 12 March 1998[1].", src: [["pv", 2, ["c", "e"]]] },
        { s: 2, q: "Where is the health centre file kept?",
          c: [["where", "box", "kept", "stored", "shelf", "reference", "room", "bay", "location", "located", "find", "looking"], ["health", "centre", "center", "file", "contract", "clinic"]],
          b: ["where", "box", "kept", "stored", "reference", "location", "file", "health"],
          r: "In **box 5**, reference **8A2.2.5**, room 2, bay 5[1].", src: [["bord", 1, ["r5"]]] },
        { s: 3, q: "How long should a public contract be kept?",
          c: [["long", "keep", "kept", "retention", "retain", "years", "destroy", "dispose", "disposal", "final", "period"], ["contract", "contracts", "public", "file"]],
          b: ["long", "keep", "retention", "public", "years", "destroy", "dispose", "period", "contracts"],
          r: "**10 years after final acceptance**. After that, the retention schedule says to keep it, with no disposal[1].", src: [["tg", 1, ["m"]]] },
        { s: 4, q: "Retrace the health centre contract.",
          c: [["retrace", "history", "timeline", "chronology", "steps", "story", "sequence"]],
          b: ["health", "centre", "contract"],
          r: "Here are the three dates your documents give.",
          l: [["27 Feb 1998", "Deadline for submitting a bid[1]"], ["12 Mar 1998", "Contract awarded to Sèdjro Bâtiment[1]"], ["14 June 2019", "File transferred to the archives[2]"]],
          src: [["pv", 2, ["b", "c", "e"]], ["bord", 1, ["a", "r5"]]] },
        { q: "How many companies submitted a bid?",
          c: [["bid", "bids", "bidder", "bidders", "submitted", "candidates", "tender", "competitors"]],
          r: "**Five** companies submitted their bid on time. A sixth one arrived late and was not opened[1].", src: [["pv", 2, ["b"]]] },
        { q: "How long did the works last?",
          c: [["long", "duration", "months", "last", "lasted"], ["works", "work", "construction", "building", "site"]],
          b: ["works", "construction", "last"],
          r: "**Seven months** were planned, counting from the start order[1].", src: [["pv", 2, ["d"]]] },
        { q: "What was to be built?",
          c: [["rooms", "caretaker", "fence", "district", "zongo", "purpose", "built", "building"]], b: ["what"],
          r: "An **eight-room health centre** in the Zongo district, with a fence and a house for the caretaker[1].", src: [["pv", 2, ["a"]]] },
        { q: "On what date was the contract awarded?",
          c: [["when", "date", "day"], ["awarded", "award", "decision", "decided", "signed", "committee", "contract"]],
          b: ["when", "date", "awarded"],
          r: "On **12 March 1998**[1].", src: [["pv", 2, ["c", "e"]]] },
        { q: "Which department transferred these files, and when?",
          c: [["transferred", "transfer", "transferring", "deposited", "handed", "arrive", "arrived"]], b: ["archives", "when", "department"],
          r: "The **technical department**, on **14 June 2019**[1].", src: [["bord", 1, ["a"]]] },
        { q: "How many boxes are in the transfer?",
          c: [["many", "number", "volume", "metres", "linear"], ["box", "boxes", "transfer", "metres", "linear"]],
          b: ["boxes", "transfer", "linear", "number"],
          r: "**Twelve boxes**, or 1.2 linear metres, for records from 1994 to 2006[1].", src: [["bord", 1, ["b"]]] },
        { q: "Where is the schools file?",
          c: [["school", "schools"]], w: 3, b: ["file", "box", "where"],
          r: "In **box 6**, reference **8A2.2.6**, room 2, bay 6. It dates from 1999[1].", src: [["bord", 1, ["r6"]]] },
        { q: "Where is the bus station file?",
          c: [["bus", "station"]], w: 3, b: ["file", "box", "where"],
          r: "In **box 4**, reference **8A2.2.4**, room 2, bay 5. It dates from 1996[1].", src: [["bord", 1, ["r4"]]] },
        { q: "What does the retention schedule say?",
          c: [["schedule", "rules"]], b: ["retention"],
          r: "A period and a final action for each type of record.",
          m: [["", "Retention period", "Final action"], ["Public contracts", "10 years after final acceptance[1]", "Keep[1]"], ["Purchase orders", "10 years[1]", "Dispose[1]"], ["Ordinary mail", "2 years[1]", "Dispose[1]"]],
          src: [["tg", 1, ["m", "o", "k"]]] },
        { q: "Can purchase orders be destroyed?",
          c: [["order", "orders", "purchase"]],
          r: "Yes, **after 10 years**, with a signed disposal list[1].", src: [["tg", 1, ["o", "v"]]] },
        { q: "What should be done with ordinary mail?",
          c: [["mail", "letter", "letters", "correspondence"]],
          r: "Keep it for **2 years**, then dispose of it with a signed list[1].", src: [["tg", 1, ["k", "v"]]] },
        { q: "What is needed to dispose of a record?",
          c: [["dispose", "disposal", "destroy", "destruction", "discard", "throw"]],
          r: "A **signed disposal list**, in every case[1]. The retention schedule gives the period to respect first.", src: [["tg", 1, ["v"]]] },
        { q: "Summarise these three documents.",
          c: [["summarise", "summarize", "summary", "overview", "gist", "content"]],
          r: "In 1998, the town awards the construction of a health centre to **Sèdjro Bâtiment**[1]. The file reaches the archives in 2019, in box 5[2]. The retention schedule says to hold these files for 10 years, then to keep them[3].", src: [["pv", 2, ["a", "c", "e"]], ["bord", 1, ["a", "r5"]], ["tg", 1, ["m"]]] }
      ],
      hors: "Who was the mayor in 1998?"
    },
    {
      id: "mairie", nom: "Town hall", ico: "i-bank", lieu: "Rivemar town hall", profil: "Administration publique",
      page: "/en/administrations/", lien: "Ragoria for town halls",
      docs: {
        arr: {
          t: "Central market by-law", s: "PDF, 2024", f: "Bylaw_2024_018.pdf", n: 3, g: "acte",
          p: { 2: [
            ["h", "Article 2. Opening hours"],
            ["p", "a", "The central market is open every day, from 6 am to 7 pm."],
            ["h", "Article 3. Fee"],
            ["p", "b", "Each stall pays a fee of 200 FCFA a day, against a numbered receipt."],
            ["h", "Article 5. Empty stalls"],
            ["p", "c", "A stall left empty for thirty days without a reason is given to another trader."],
            ["h", "Article 7. Entry into force"],
            ["p", "d", "This by-law applies from 1 April 2024."]
          ] }
        },
        del: {
          t: "Council vote on the budget", s: "Scan from 2026", f: "Council_vote_2026_03_budget.pdf", n: 5, g: "scan",
          p: { 3: [
            ["h", "Decision"],
            ["p", "a", "The town council adopts the 2026 budget, set at 412,000,000 FCFA in income and spending."],
            ["p", "b", "65,000,000 FCFA are set aside to repair three primary schools."],
            ["p", "c", "40,000,000 FCFA go to the upkeep of rural roads."],
            ["p", "d", "Adopted on 27 March 2026 by 17 votes to 4."]
          ] }
        },
        gui: {
          t: "Civil registry counter guide", s: "Word, 12 pages", f: "Civil_registry_guide.docx", n: 12, g: "texte",
          p: { 4: [
            ["h", "Copy of a birth certificate"],
            ["p", "a", "The applicant shows an identity document and gives the certificate number. Without a number, they give the date and place of birth."],
            ["p", "b", "The copy is handed over within three working days. It costs 500 FCFA."],
            ["h", "Request made by a relative"],
            ["p", "c", "The relative also brings a signed authorisation and a copy of the person’s identity document."]
          ] }
        }
      },
      faits: [
        { s: 1, q: "What is needed for a birth certificate?",
          c: [["birth", "certificate", "copy"], ["needed", "need", "papers", "documents", "bring", "provide", "required", "get", "obtain", "request", "want", "identity"]],
          b: ["papers", "birth", "needed", "bring"],
          r: "An **identity document** and the **certificate number**. Without a number, the date and place of birth are enough[1]. A relative also brings a signed authorisation and a copy of the person’s identity document[1].", src: [["gui", 4, ["a", "c"]]] },
        { s: 2, q: "How much does a market stall pay?",
          c: [["much", "price", "fee", "tax", "pay", "pays", "cost", "costs", "rate", "amount"], ["stall", "stalls", "market", "trader", "traders", "seller", "fee"]],
          b: ["stall", "fee", "market", "pay"],
          r: "**200 FCFA a day**, against a numbered receipt[1].", src: [["arr", 2, ["b"]]] },
        { s: 3, q: "How much is planned for schools in 2026?",
          c: [["school", "schools", "education"]], b: ["repair", "repairs", "renovate", "works", "budget"],
          r: "**65,000,000 FCFA**, to repair three primary schools. The total budget is 412,000,000 FCFA[1].", src: [["del", 3, ["a", "b"]]] },
        { s: 4, q: "What happens to an empty stall?",
          c: [["empty", "unused", "abandoned", "vacant", "absent", "away", "unoccupied"], ["stall", "stalls", "place", "market", "trader"]],
          b: ["empty", "stall", "vacant", "lose"],
          r: "After **thirty days without a reason**, it is given to another trader[1].", src: [["arr", 2, ["c"]]] },
        { q: "What time does the market open?",
          c: [["time", "hours", "open", "opens", "opening", "close", "closes", "closing", "sunday", "saturday", "monday"]],
          b: ["market"],
          r: "Every day, **from 6 am to 7 pm**[1].", src: [["arr", 2, ["a"]]] },
        { q: "Since when does the by-law apply?",
          c: [["bylaw", "law", "apply", "applies", "force", "regulation"], ["when", "date", "since", "force", "apply", "applies"]],
          r: "Since **1 April 2024**[1].", src: [["arr", 2, ["d"]]] },
        { q: "What is the town’s budget?",
          c: [["budget", "income", "spending"]],
          b: ["total", "town"],
          r: "**412,000,000 FCFA** for 2026, in income and spending[1].", src: [["del", 3, ["a"]]] },
        { q: "How much for rural roads?",
          c: [["road", "roads", "rural"]],
          r: "**40,000,000 FCFA**, for upkeep[1].", src: [["del", 3, ["c"]]] },
        { q: "How did the council vote?",
          c: [["vote", "votes", "voted", "against", "council", "adopted", "councillor"]], w: 1,
          r: "The budget passed on 27 March 2026 with **17 votes for and 4 against**[1].", src: [["del", 3, ["d"]]] },
        { q: "How much does the copy cost, and how long does it take?",
          c: [["copy", "certificate", "birth"], ["price", "cost", "costs", "much", "long", "time", "wait", "days", "take", "fee"]],
          b: ["price", "cost", "long", "much", "wait", "take"],
          r: "**500 FCFA**, and the copy is handed over **within three working days**[1].", src: [["gui", 4, ["b"]]] },
        { q: "Can a relative ask for the certificate for me?",
          c: [["relative", "authorisation", "authorization", "parent", "family", "brother", "sister", "husband", "wife", "someone", "behalf"], ["certificate", "copy", "ask", "collect", "birth", "authorisation", "relative", "behalf"]],
          b: ["relative", "authorisation", "parent", "family", "brother", "sister", "behalf"],
          r: "Yes, with a **signed authorisation** and a copy of the person’s identity document, as well as their own[1].", src: [["gui", 4, ["a", "c"]]] },
        { q: "Summarise these three documents.",
          c: [["summarise", "summarize", "summary", "overview", "gist", "content"]],
          r: "The by-law sets the market’s opening hours and the fee of **200 FCFA a day**[1]. The council voted a budget of **412,000,000 FCFA** for 2026[2]. The guide explains how to issue a copy of a birth certificate[3].", src: [["arr", 2, ["a", "b"]], ["del", 3, ["a"]], ["gui", 4, ["a", "b"]]] }
      ],
      hors: "How many people live in the town?"
    },
    {
      id: "notaire", nom: "Notary, lawyer", ico: "i-scale", lieu: "A notary’s office", profil: "Notaire ou huissier",
      page: "/en/notaires-avocats/", lien: "Ragoria for notaries and lawyers",
      docs: {
        bail: {
          t: "Commercial lease", s: "PDF, 9 pages", f: "Lease_Palm_Street.pdf", n: 9, g: "acte",
          p: { 4: [
            ["h", "Article 4. Term"],
            ["p", "a", "The lease runs for three years, from 1 January 2025 to 31 December 2027."],
            ["h", "Article 5. Rent"],
            ["p", "b", "The monthly rent is set at 450,000 FCFA, payable by the 5th of each month."],
            ["h", "Article 6. Deposit"],
            ["p", "c", "The tenant pays 900,000 FCFA on signature."],
            ["h", "Article 9. Termination"],
            ["p", "d", "Either party may end the lease with six months’ notice, served by a bailiff."],
            ["h", "Article 10. Subletting"],
            ["p", "e", "Subletting is forbidden without the landlord’s written consent."]
          ] }
        },
        ave: {
          t: "Amendment no. 1", s: "Scan from 2026", f: "Amendment_1_Palm_Street.pdf", n: 2, g: "scan",
          p: { 1: [
            ["h", "Article 1. New rent"],
            ["p", "a", "From 1 January 2027, the monthly rent rises to 495,000 FCFA. This clause replaces article 5 of the lease."],
            ["h", "Article 2. Other clauses"],
            ["p", "b", "The other clauses of the lease remain unchanged."],
            ["p", "c", "Signed by both parties on 4 December 2026."]
          ] }
        },
        com: {
          t: "Sale agreement", s: "Word, plot 214", f: "Sale_agreement_plot_214.docx", n: 6, g: "texte",
          p: { 3: [
            ["h", "Property sold"],
            ["p", "a", "Plot no. 214, with an area of 500 m²."],
            ["h", "Price"],
            ["p", "b", "32,000,000 FCFA. On signature, the buyer pays a 10% deposit of 3,200,000 FCFA."],
            ["h", "Condition"],
            ["p", "c", "The sale depends on the land title being issued to the seller."],
            ["p", "d", "Without a land title before 30 June 2027, the deposit is returned to the buyer."]
          ] }
        }
      },
      faits: [
        { s: 1, q: "What is the rent in 2027?",
          c: [["rent", "rental", "tenant", "monthly"]],
          b: ["today", "current", "2027", "new", "now", "increase", "increased", "raise", "monthly"],
          r: "**495,000 FCFA a month** since 1 January 2027, according to the amendment[1]. The original lease set it at 450,000 FCFA[2].", src: [["ave", 1, ["a"]], ["bail", 4, ["b"]]] },
        { s: 2, q: "How much notice to leave the premises?",
          c: [["notice", "leave", "terminate", "termination", "end", "quit", "cancel"]],
          b: ["notice", "lease", "premises"],
          r: "**Six months**, served by a bailiff. The rule applies to both parties[1].", src: [["bail", 4, ["d"]]] },
        { s: 3, q: "What is holding up the land sale?",
          c: [["holding", "blocking", "blocks", "condition", "waiting", "title", "missing", "delay", "delayed", "completed", "final", "pending"]],
          b: ["sale", "land", "plot", "214"],
          r: "It is waiting for the **land title to be issued to the seller**[1]. Without a title before 30 June 2027, the deposit is returned to the buyer[1].", src: [["com", 3, ["c", "d"]]] },
        { s: 4, q: "Compare the lease and the amendment.",
          c: [["compare", "comparison", "difference", "differences", "change", "changes", "changed", "modified"]],
          b: ["lease", "amendment"],
          r: "Only the rent changes.",
          m: [["", "Lease", "Amendment no. 1"], ["Monthly rent", "450,000 FCFA[1]", "495,000 FCFA[2]"], ["From", "1 January 2025[1]", "1 January 2027[2]"], ["Other clauses", "Articles 4 to 10[1]", "Unchanged[2]"]],
          src: [["bail", 4, ["a", "b"]], ["ave", 1, ["a", "b"]]] },
        { q: "How long does the lease last?",
          c: [["long", "term", "duration", "last", "expire", "expires", "years", "ends"], ["lease", "contract"]],
          b: ["long", "last", "expire", "term"],
          r: "**Three years**, from 1 January 2025 to 31 December 2027[1].", src: [["bail", 4, ["a"]]] },
        { q: "What is the lease deposit?",
          c: [["deposit", "guarantee"]], b: ["lease", "tenant"],
          r: "**900,000 FCFA**, paid on signature[1].", src: [["bail", 4, ["c"]]] },
        { q: "What day is the rent due?",
          c: [["due", "payable", "when", "day", "date"], ["rent"]],
          b: ["when", "day", "due", "payable"],
          r: "By **the 5th of each month** at the latest[1].", src: [["bail", 4, ["b"]]] },
        { q: "Can the tenant sublet?",
          c: [["sublet", "subletting", "sublease"]], w: 3, b: ["allowed", "right", "tenant"],
          r: "No, unless the **landlord agrees in writing**[1].", src: [["bail", 4, ["e"]]] },
        { q: "What is the price of plot 214?",
          c: [["price", "much", "cost", "costs", "worth", "amount", "value"], ["plot", "land", "sale", "214", "sold"]],
          b: ["price", "plot", "cost"],
          r: "**32,000,000 FCFA**, including a 3,200,000 FCFA deposit on signature[1].", src: [["com", 3, ["b"]]] },
        { q: "How much does the buyer pay up front?",
          c: [["buyer", "upfront", "front", "advance"]], b: ["title", "returned", "refund"],
          r: "**10% of the price, or 3,200,000 FCFA**, paid on signature[1]. It is returned to the buyer if the land title does not arrive before 30 June 2027[1].", src: [["com", 3, ["b", "d"]]] },
        { q: "What is the area of the plot?",
          c: [["area", "surface", "size", "big", "large", "metres", "m2"]], w: 3, b: ["plot", "land"],
          r: "**500 m²**[1].", src: [["com", 3, ["a"]]] },
        { q: "What is the deadline for the land title?",
          c: [["deadline", "before", "date", "when", "limit"], ["title", "land", "sale", "plot"]],
          b: ["deadline", "date", "when"],
          r: "**30 June 2027**. After that date, the deposit is returned to the buyer[1].", src: [["com", 3, ["d"]]] },
        { q: "Summarise these three documents.",
          c: [["summarise", "summarize", "summary", "overview", "gist", "content"]],
          r: "Premises are let for three years, with six months’ notice[1]. The rent rises to **495,000 FCFA** in 2027[2]. The sale of plot 214, at **32,000,000 FCFA**, is waiting for the land title[3].", src: [["bail", 4, ["a", "d"]], ["ave", 1, ["a"]], ["com", 3, ["a", "b", "c"]]] }
      ],
      hors: "Who owns the plot next to number 214?"
    },
    {
      id: "banque", nom: "Bank, microfinance", ico: "i-coins", lieu: "A microfinance institution", profil: "Banque ou microfinance",
      page: "/en/banques-microfinance/", lien: "Ragoria for banks and microfinance",
      docs: {
        conv: {
          t: "Loan agreement", s: "PDF, loan 2041", f: "Loan_agreement_2041.pdf", n: 6, g: "acte",
          p: { 2: [
            ["p", "a", "Caisse Horizon lends 25,000,000 FCFA to Établissements Koffi & Fils."],
            ["p", "b", "The rate is 9.5% a year. The loan is repaid in 36 monthly instalments, from 1 April 2026."],
            ["p", "c", "As collateral, the borrower pledges the printing machine being financed."],
            ["p", "d", "An instalment more than ten days late carries a penalty of 2% of the amount due."],
            ["p", "e", "Signed in two copies on 10 February 2026. The funds are paid out on 1 March 2026."]
          ] }
        },
        pv: {
          t: "Credit committee minutes", s: "Word, February 2026", f: "Credit_committee_20260203.docx", n: 5, g: "texte",
          p: { 3: [
            ["h", "Item 4. File 2041"],
            ["p", "a", "Application received on 12 January 2026, to buy a printing machine."],
            ["p", "b", "Approved on 3 February 2026, provided the machine is pledged."],
            ["h", "Item 5. File 2044"],
            ["p", "c", "Decision postponed: the 2025 financial statements are missing."]
          ] }
        },
        pol: {
          t: "Credit policy", s: "PDF, version 3", f: "Credit_policy_V3.pdf", n: 18, g: "acte",
          p: { 7: [
            ["h", "Collateral"],
            ["p", "a", "Without collateral, a loan may not exceed 3,000,000 FCFA."],
            ["h", "Control"],
            ["p", "b", "Above 10,000,000 FCFA, sign-off from the compliance department is mandatory."],
            ["h", "Timing"],
            ["p", "c", "A complete file is processed in ten working days."]
          ] }
        }
      },
      faits: [
        { s: 1, q: "What collateral covers loan 2041?",
          c: [["collateral", "pledge", "pledged", "guarantee", "secured", "security", "covers"]],
          b: ["2041", "loan"],
          r: "The **printing machine** bought with the loan, which is pledged[1]. The committee had made it a condition[2].", src: [["conv", 2, ["c"]], ["pv", 3, ["b"]]] },
        { s: 2, q: "Retrace file 2041.",
          c: [["retrace", "history", "timeline", "chronology", "steps", "story"]],
          b: ["2041", "file"],
          r: "Four dates, taken from two documents.",
          l: [["12 Jan 2026", "Application received[1]"], ["3 Feb 2026", "Approved by the committee[1]"], ["10 Feb 2026", "Agreement signed[2]"], ["1 Mar 2026", "Funds paid out[2]"]],
          src: [["pv", 3, ["a", "b"]], ["conv", 2, ["e"]]] },
        { s: 3, q: "Does loan 2041 need compliance sign-off?",
          c: [["compliance", "signoff", "sign", "control"]],
          b: ["2041", "loan"],
          r: "**Yes**. Sign-off is mandatory above 10,000,000 FCFA[1], and this loan is for 25,000,000 FCFA[2].", src: [["pol", 7, ["b"]], ["conv", 2, ["a"]]] },
        { s: 4, q: "What happens if a payment is late?",
          c: [["late", "penalty", "overdue", "unpaid", "arrears", "delay"]],
          b: ["payment", "instalment", "client", "borrower", "pays"],
          r: "After **ten days’ delay**, a penalty of **2% of the amount due** applies[1].", src: [["conv", 2, ["d"]]] },
        { q: "How much is the loan?",
          c: [["amount", "much", "sum", "borrow", "borrowed", "lent"], ["loan", "credit", "2041", "koffi", "borrow", "borrowed"]],
          b: ["amount", "much", "sum"],
          r: "**25,000,000 FCFA**, lent to Établissements Koffi & Fils[1].", src: [["conv", 2, ["a"]]] },
        { q: "What is the interest rate?",
          c: [["rate", "interest", "percentage"]],
          r: "**9.5% a year**[1].", src: [["conv", 2, ["b"]]] },
        { q: "Over what period is the loan repaid?",
          c: [["period", "repaid", "repay", "repayment", "instalments", "months", "long"]],
          b: ["period", "repaid", "instalments", "first", "start"],
          r: "**36 monthly instalments**, from 1 April 2026[1].", src: [["conv", 2, ["b"]]] },
        { q: "What is the limit for a loan without collateral?",
          c: [["limit", "maximum", "exceed", "without", "unsecured", "ceiling"], ["collateral", "loan", "credit"]],
          b: ["without", "limit", "maximum", "unsecured"],
          r: "**3,000,000 FCFA**[1].", src: [["pol", 7, ["a"]]] },
        { q: "How long does it take to process a file?",
          c: [["long", "time", "process", "processed", "processing", "wait", "turnaround"], ["file", "application", "process", "processed", "processing"]],
          b: ["process", "processed", "long"],
          r: "**Ten working days**, if the file is complete[1].", src: [["pol", 7, ["c"]]] },
        { q: "Why is file 2044 on hold?",
          c: [["2044"]],
          r: "The decision is postponed: the **2025 financial statements** are missing[1].", src: [["pv", 3, ["c"]]] },
        { q: "When were the funds paid out?",
          c: [["funds", "disbursed", "disbursement", "payout", "money", "released"]],
          b: ["when", "date"],
          r: "On **1 March 2026**[1].", src: [["conv", 2, ["e"]]] },
        { q: "What did the committee decide?",
          c: [["committee", "decide", "decided", "decision", "approved", "accepted", "refused"]],
          r: "It **approved** file 2041, provided the machine is pledged. File 2044 is postponed[1].", src: [["pv", 3, ["b", "c"]]] },
        { q: "Summarise these three documents.",
          c: [["summarise", "summarize", "summary", "overview", "gist", "content"]],
          r: "The institution lends **25,000,000 FCFA** to Koffi & Fils, over 36 months[1]. The committee approved it on 3 February 2026[2]. The credit policy requires sign-off above 10,000,000 FCFA[3].", src: [["conv", 2, ["a", "b"]], ["pv", 3, ["b"]], ["pol", 7, ["b"]]] }
      ],
      hors: "What is the yearly turnover of Koffi & Fils?"
    },
    {
      id: "rh", nom: "Human resources", ico: "i-people", lieu: "The staff office of a small company", profil: "Entreprise",
      page: "/en/ressources-humaines/", lien: "Ragoria for human resources",
      docs: {
        reg: {
          t: "Staff handbook", s: "PDF, 24 pages", f: "Staff_handbook.pdf", n: 24, g: "acte",
          p: { 9: [
            ["h", "Article 31. Paid leave"],
            ["p", "a", "Employees are entitled to 24 working days of leave a year, plus one day after two years of service."],
            ["h", "Article 32. Sickness"],
            ["p", "b", "Employees tell their manager the same day and hand in a medical certificate within 48 hours."],
            ["h", "Article 35. Lateness"],
            ["p", "c", "On the third unjustified late arrival in the same month, the employee receives a written warning."]
          ] }
        },
        note: {
          t: "Memo on leave", s: "Signed scan", f: "Leave_memo_2027.pdf", n: 1, g: "scan",
          p: { 1: [
            ["p", "a", "Leave requests are submitted at least fifteen days before departure."],
            ["p", "b", "From 15 July to 31 August, no more than two people may be away at the same time in each department."],
            ["p", "c", "Days left over from 2026 can be taken until 31 March 2027."]
          ] }
        },
        tel: {
          t: "Remote work agreement", s: "Word, 4 pages", f: "Remote_work_agreement.docx", n: 4, g: "texte",
          p: { 2: [
            ["p", "a", "After six months in the company, an employee may work remotely two days a week."],
            ["p", "b", "On Tuesdays, everyone is in the office."],
            ["p", "c", "The company provides the computer and pays 10,000 FCFA a month for the internet connection."]
          ] }
        }
      },
      faits: [
        { s: 1, q: "How many days of leave after two years?",
          c: [["many", "number", "entitled", "days", "annual", "yearly"], ["leave", "holiday", "holidays", "vacation", "seniority", "off"]],
          b: ["many", "days", "years", "entitled", "two", "seniority"],
          calc: 1, r: "**25 working days**: 24 days a year, plus one day after two years of service[1].", src: [["reg", 9, ["a"]]] },
        { s: 2, q: "When should I submit my leave request?",
          c: [["when", "before", "advance", "submit", "request", "ask", "notice", "deadline"], ["leave", "holiday", "vacation", "departure"]],
          b: ["when", "submit", "request", "advance"],
          r: "At least **fifteen days before departure**[1]. From 15 July to 31 August, no more than two people may be away at the same time in each department[1].", src: [["note", 1, ["a", "b"]]] },
        { s: 3, q: "Who can work remotely?",
          c: [["remote", "remotely", "home", "telework", "distance"]],
          b: ["who", "allowed", "work", "days"],
          r: "Any employee **after six months** in the company, two days a week. On Tuesdays, everyone is in the office[1].", src: [["tel", 2, ["a", "b"]]] },
        { s: 4, q: "What should I do if I am sick?",
          c: [["sick", "sickness", "ill", "illness", "medical", "doctor"]], b: ["certificate", "tell", "hours"],
          r: "Tell your manager **the same day**, then hand in a medical certificate **within 48 hours**[1].", src: [["reg", 9, ["b"]]] },
        { q: "What happens after repeated lateness?",
          c: [["late", "lateness", "warning", "sanction"]], b: ["three", "third"],
          r: "A **written warning** on the third unjustified late arrival in the same month[1].", src: [["reg", 9, ["c"]]] },
        { q: "Who pays for the internet when working remotely?",
          c: [["internet", "connection", "computer", "equipment", "laptop", "allowance"]], w: 1,
          r: "**The company**: it provides the computer and pays 10,000 FCFA a month for the connection[1].", src: [["tel", 2, ["c"]]] },
        { q: "Until when can I take my 2026 days?",
          c: [["left", "leftover", "remaining", "2026", "carry", "unused"]],
          b: ["leave", "days"],
          r: "Until **31 March 2027**[1].", src: [["note", 1, ["c"]]] },
        { q: "How many people can be away in August?",
          c: [["august", "july", "summer", "same", "away"], ["people", "leave", "department", "away", "holiday", "summer"]],
          b: ["august", "july", "summer", "people"],
          r: "**Two at most** per department, from 15 July to 31 August[1].", src: [["note", 1, ["b"]]] },
        { q: "Which day must everyone be in the office?",
          c: [["tuesday", "tuesdays", "office", "attendance", "present"]],
          r: "**Tuesday**, for everyone[1].", src: [["tel", 2, ["b"]]] },
        { q: "Summarise these three documents.",
          c: [["summarise", "summarize", "summary", "overview", "gist", "content"]],
          r: "The handbook gives **24 days of leave** a year, plus one day after two years[1]. The memo asks for fifteen days’ notice[2]. The agreement allows two days of remote work a week after six months[3].", src: [["reg", 9, ["a"]], ["note", 1, ["a"]], ["tel", 2, ["a"]]] }
      ],
      hors: "What is the director’s salary?"
    },
    {
      id: "ong", nom: "NGO, project", ico: "i-drop", lieu: "A drinking water project", profil: "ONG ou institution",
      page: "/en/ong-projets/", lien: "Ragoria for NGOs and projects",
      docs: {
        conv: {
          t: "Grant agreement", s: "PDF, 14 pages", f: "Grant_agreement_Rivages.pdf", n: 14, g: "acte",
          p: { 5: [
            ["p", "a", "The Rivages Foundation funds 70% of the project, or 58,800,000 FCFA out of a budget of 84,000,000 FCFA."],
            ["p", "b", "The association sends a technical and financial report within thirty days of the end of each quarter."],
            ["p", "c", "Any expense over 1,000,000 FCFA requires three quotes."],
            ["p", "d", "The project ends on 31 December 2027."]
          ] }
        },
        rap: {
          t: "Third quarter report", s: "Word, 16 pages", f: "Report_Q3_2026.docx", n: 16, g: "texte",
          p: { 6: [
            ["h", "Progress"],
            ["p", "a", "As of 30 September 2026, eight of the twelve boreholes are in service."],
            ["p", "b", "Two boreholes are behind schedule because of the rainy season."],
            ["h", "Training"],
            ["p", "c", "In the villages, 540 people have learned to maintain the pumps."]
          ] }
        },
        bud: {
          t: "Budget tracking", s: "Excel", f: "Budget_tracking_2026.xlsx", n: 1, g: "tableau",
          p: { 1: [
            ["t", ["Line", "Planned (FCFA)", "Spent (FCFA)"], [
              ["f", "Boreholes", "60,000,000", "41,500,000"],
              ["o", "Training", "9,000,000", "6,500,000"],
              ["t", "Transport", "6,000,000", "5,200,000"],
              ["g", "Management", "9,000,000", "6,300,000"]
            ]]
          ] }
        }
      },
      faits: [
        { s: 1, q: "How many boreholes are left to finish?",
          c: [["borehole", "boreholes", "well", "wells", "pumps", "drilling"]],
          b: ["many", "left", "finish", "remaining", "service"],
          r: "**Four**. As of 30 September 2026, eight of the twelve boreholes were in service[1]. Two are behind schedule because of the rainy season[1].", src: [["rap", 6, ["a", "b"]]] },
        { s: 2, q: "How much is left for training?",
          c: [["training", "train"], ["left", "budget", "money", "much", "balance", "spent", "available", "line", "remaining"]],
          b: ["left", "balance", "money", "budget", "remaining"],
          calc: 1, r: "**2,500,000 FCFA**: 9,000,000 planned, 6,500,000 already spent[1].", src: [["bud", 1, ["o"]]] },
        { s: 3, q: "When is the next report due?",
          c: [["report", "reporting"]],
          b: ["when", "send", "due", "next", "deadline"],
          r: "Within **thirty days** of the end of the quarter. It must be technical and financial[1].", src: [["conv", 5, ["b"]]] },
        { s: 4, q: "Above what amount are three quotes needed?",
          c: [["quote", "quotes", "purchase", "purchases", "buy", "buying"]],
          b: ["three", "amount", "above", "rule", "expense"],
          r: "Above **1,000,000 FCFA**[1].", src: [["conv", 5, ["c"]]] },
        { q: "What share does the foundation fund?",
          c: [["fund", "funds", "funded", "funding", "share", "percentage", "grant", "gives", "pays", "contribute"], ["foundation", "donor", "rivages", "project"]],
          b: ["share", "fund", "much"],
          r: "**70%**, or 58,800,000 FCFA[1].", src: [["conv", 5, ["a"]]] },
        { q: "What is the project budget?",
          c: [["budget", "cost", "costs", "total"]],
          b: ["project", "total"],
          r: "**84,000,000 FCFA** in all[1].", src: [["conv", 5, ["a"]]] },
        { q: "When does the project end?",
          c: [["end", "ends", "finish", "finishes", "over", "duration", "date", "close"], ["project", "agreement", "end"]],
          b: ["when", "end", "ends"],
          r: "On **31 December 2027**[1].", src: [["conv", 5, ["d"]]] },
        { q: "How many people have been trained?",
          c: [["people", "villagers", "beneficiaries", "participants", "trained"]], w: 2,
          b: ["many", "trained"],
          r: "**540 people**, in the villages, to maintain the pumps[1].", src: [["rap", 6, ["c"]]] },
        { q: "How much is left for transport?",
          c: [["transport", "fuel", "vehicle", "vehicles", "travel"]],
          calc: 1, r: "**800,000 FCFA**: 6,000,000 planned, 5,200,000 already spent[1].", src: [["bud", 1, ["t"]]] },
        { q: "Why are some boreholes behind schedule?",
          c: [["why", "cause", "reason", "behind", "late", "delayed"], ["borehole", "boreholes", "late", "behind", "delayed", "site"]],
          b: ["why", "behind", "late", "cause"],
          r: "Because of the **rainy season**. Two boreholes are affected[1].", src: [["rap", 6, ["b"]]] },
        { q: "How much is left for management?",
          c: [["management", "administrative", "overheads", "running"]],
          calc: 1, r: "**2,700,000 FCFA**: 9,000,000 planned, 6,300,000 already spent[1].", src: [["bud", 1, ["g"]]] },
        { q: "Summarise these three documents.",
          c: [["summarise", "summarize", "summary", "overview", "gist", "content"]],
          r: "The Rivages Foundation funds **70%** of a project worth 84,000,000 FCFA[1]. At the end of September 2026, **eight of the twelve boreholes** are in service[2]. The boreholes line has spent 41,500,000 FCFA out of 60,000,000[3].", src: [["conv", 5, ["a"]], ["rap", 6, ["a"]], ["bud", 1, ["f"]]] }
      ],
      hors: "Who chairs the Rivages Foundation?"
    },
    {
      id: "ecole", nom: "School, university", ico: "i-ecole", lieu: "Rivemar school", profil: "École ou université",
      page: "/en/ecoles-universites/", lien: "Ragoria for schools and universities",
      docs: {
        reg: {
          t: "School rules", s: "PDF, 12 pages", f: "School_rules.pdf", n: 12, g: "acte",
          p: { 4: [
            ["h", "Article 8. Absences"],
            ["p", "a", "Every absence is explained in writing within two days. After three unexplained absences, the parents are called in."],
            ["h", "Article 9. Late arrival"],
            ["p", "b", "The gate closes at 7.30 am. A pupil who is late goes to the supervisor’s office."],
            ["h", "Article 12. Phones"],
            ["p", "c", "Phones stay switched off in the bag. If one is confiscated, a parent comes to collect it."]
          ] }
        },
        pv: {
          t: "Council minutes", s: "Scan, December 2026", f: "Council_minutes_2026-12-11.pdf", n: 3, g: "scan",
          p: { 2: [
            ["p", "a", "The pass mark remains set at 10 out of 20."],
            ["p", "b", "A maths support class opens on 16 January 2027, every Saturday from 9 am to 11 am."],
            ["p", "c", "School reports will be handed to parents on Friday 5 February 2027."]
          ] }
        },
        fra: {
          t: "School fees", s: "Excel, 2026-2027", f: "Fees_2026-2027.xlsx", n: 1, g: "tableau",
          p: { 1: [
            ["t", ["Year", "Registration (FCFA)", "Tuition (FCFA)"], [
              ["a", "Years 7 and 8", "10,000", "90,000"],
              ["b", "Years 9 and 10", "10,000", "105,000"],
              ["c", "Years 11 to 13", "15,000", "130,000"]
            ]],
            ["p", "d", "Tuition is paid in three instalments: October, January and April. A receipt is given for each payment."]
          ] }
        }
      },
      faits: [
        { s: 1, q: "How much does Year 9 cost?",
          c: [["9", "ninth", "10", "tenth"]], b: ["cost", "year", "much", "pay", "price", "fees", "tuition"],
          calc: 1, r: "**115,000 FCFA**: 105,000 for tuition and 10,000 for registration[1]. Tuition is paid in three instalments[1].", src: [["fra", 1, ["b", "d"]]] },
        { s: 2, q: "What happens after three absences?",
          c: [["absence", "absent", "missed", "missing", "skip", "skipping"], ["three", "happens", "happen", "risk", "parent", "consequence", "unexplained", "called"]],
          b: ["three", "absence", "parent"],
          r: "**The parents are called in** if the three absences are unexplained[1].", src: [["reg", 4, ["a"]]] },
        { s: 3, q: "When are school reports handed out?",
          c: [["report", "reports", "grades", "results"]], b: ["when", "handed", "date", "parents"],
          r: "**On Friday 5 February 2027**, to the parents[1].", src: [["pv", 2, ["c"]]] },
        { s: 4, q: "Can pupils use their phone?",
          c: [["phone", "mobile", "cellphone", "smartphone", "confiscated"]], b: ["pupil", "use", "bag", "allowed"],
          r: "**No.** It stays switched off in the bag. If it is confiscated, a parent comes to collect it[1].", src: [["reg", 4, ["c"]]] },
        { q: "How do you explain an absence?",
          c: [["absence", "absent", "sick", "missed"], ["explain", "justify", "writing", "note", "excuse", "letter", "inform", "sick"]],
          b: ["explain", "writing", "how"],
          r: "**In writing**, within two days[1].", src: [["reg", 4, ["a"]]] },
        { q: "What time does the gate close?",
          c: [["gate", "late", "morning", "closes", "close", "arrive", "supervisor"]], b: ["gate", "time", "close", "late", "child", "son", "daughter", "kid"],
          r: "**At 7.30 am**. A pupil who is late goes to the supervisor’s office[1].", src: [["reg", 4, ["b"]]] },
        { q: "Is there a support class?",
          c: [["support", "maths", "math", "mathematics", "saturday", "tutoring", "extra"]], w: 1, b: ["class", "time", "help", "lesson", "lessons"],
          r: "Yes, in maths: **every Saturday from 9 am to 11 am**, from 16 January 2027[1].", src: [["pv", 2, ["b"]]] },
        { q: "What mark is needed to pass?",
          c: [["mark", "average", "grade", "score"], ["pass", "passing", "needed", "minimum", "repeat", "move"]],
          b: ["pass", "mark", "year"],
          r: "**10 out of 20**[1].", src: [["pv", 2, ["a"]]] },
        { q: "How much does Year 7 cost?",
          c: [["7", "seventh", "8", "eighth"]], b: ["cost", "year", "much", "pay", "price", "fees", "tuition"],
          calc: 1, r: "**100,000 FCFA**: 90,000 for tuition and 10,000 for registration[1].", src: [["fra", 1, ["a"]]] },
        { q: "How much does Year 12 cost?",
          c: [["11", "12", "13", "sixth"]], b: ["cost", "year", "much", "pay", "price", "fees", "tuition"],
          calc: 1, r: "**145,000 FCFA**: 130,000 for tuition and 15,000 for registration[1].", src: [["fra", 1, ["c"]]] },
        { q: "How many instalments for tuition?",
          c: [["instalment", "instalments", "installment", "installments", "times", "october", "january", "april", "receipt", "spread"]], w: 1,
          b: ["pay", "tuition", "many"],
          r: "**Three**: October, January and April. A receipt is given for each payment[1].", src: [["fra", 1, ["d"]]] },
        { q: "What are the school fees?",
          c: [["fees", "fee", "tuition", "price", "registration", "cost"]], b: ["school", "fees", "year"],
          r: "Tuition ranges from **90,000 to 130,000 FCFA** depending on the year, plus registration[1].", m: [["", "Registration", "Tuition"], ["Years 7 and 8", "10,000", "90,000"], ["Years 9 and 10", "10,000", "105,000"], ["Years 11 to 13", "15,000", "130,000"]],
          src: [["fra", 1, ["a", "b", "c"]]] },
        { q: "Summarise these three documents.",
          c: [["summarise", "summarize", "summary", "overview", "sum"]],
          r: "The rules cover absences, late arrival and phones[1]. The council keeps the pass mark at 10 out of 20 and opens a support class on Saturdays[2]. Tuition costs from 90,000 to 130,000 FCFA depending on the year, in three instalments[3].", src: [["reg", 4, ["a", "b", "c"]], ["pv", 2, ["a", "b"]], ["fra", 1, ["a", "b", "c", "d"]]] }
      ],
      hors: "What is Fatou’s average?"
    },
    {
      id: "sante", nom: "Clinic", ico: "i-sante", lieu: "A neighbourhood clinic", profil: "Clinique ou centre de santé",
      page: "/en/cliniques-sante/", lien: "Ragoria for clinics and health centres",
      docs: {
        cou: {
          t: "Power cut procedure", s: "PDF, 6 pages", f: "Power_cut_procedure.pdf", n: 6, g: "acte",
          p: { 2: [
            ["h", "1. In the first minute"],
            ["p", "a", "The generator starts by itself in under thirty seconds. If it does not, the guard starts it by hand."],
            ["h", "2. Priorities"],
            ["p", "b", "The operating theatre, the delivery room and the vaccine fridge are powered first."],
            ["h", "3. If the cut lasts"],
            ["p", "c", "After two hours, the head nurse calls the on-call technician. A full tank lasts eight hours."]
          ] }
        },
        vac: {
          t: "Vaccine fridge", s: "Posted notice, scan", f: "Vaccine_fridge_notice.pdf", n: 1, g: "scan",
          p: { 1: [
            ["p", "a", "The temperature stays between 2 °C and 8 °C."],
            ["p", "b", "It is read twice a day, at 8 am and 5 pm, then written on the sheet."],
            ["p", "c", "Above 8 °C, the vials are set aside and the pharmacist decides what happens to them."]
          ] }
        },
        con: {
          t: "Maintenance contract", s: "Word, 5 pages", f: "Generator_maintenance_contract.docx", n: 5, g: "texte",
          p: { 3: [
            ["h", "Article 4. Call-out"],
            ["p", "a", "The contractor comes within four hours, day or night."],
            ["h", "Article 5. Servicing"],
            ["p", "b", "The generator is serviced every three months. The next visit is set for 15 March 2027."],
            ["h", "Article 6. Price"],
            ["p", "c", "The yearly fee is 1,200,000 FCFA, parts not included."]
          ] }
        }
      },
      faits: [
        { s: 1, q: "What do we do if the power goes out?",
          c: [["power", "cut", "outage", "electricity", "generator", "blackout", "lights", "dark"]], b: ["do", "goes", "starts", "fails"],
          r: "The generator starts by itself **in under thirty seconds**. If it does not, **the guard starts it by hand**[1].", src: [["cou", 2, ["a"]]] },
        { s: 2, q: "Who do we call if the cut lasts?",
          c: [["call", "technician", "contact", "contractor", "phone", "repair"]], w: 1, b: ["who", "lasts", "cut", "night", "comes"],
          r: "**The on-call technician**, after two hours[1]. The contract provides for a visit **within four hours**, day or night[2].", src: [["cou", 2, ["c"]], ["con", 3, ["a"]]] },
        { s: 3, q: "What temperature should vaccines be kept at?",
          c: [["temperature", "degrees", "cold", "chain"], ["vaccine", "vaccines", "fridge", "refrigerator", "vial", "temperature", "kept"]],
          b: ["temperature", "vaccine", "store"],
          r: "**Between 2 °C and 8 °C**[1]. The temperature is read twice a day, at 8 am and 5 pm[1].", src: [["vac", 1, ["a", "b"]]] },
        { s: 4, q: "When is the next generator service?",
          c: [["service", "serviced", "servicing", "maintenance", "visit"]], b: ["when", "next", "generator", "date"],
          r: "**On 15 March 2027**. The generator is serviced every three months[1].", src: [["con", 3, ["b"]]] },
        { q: "Which rooms are powered first?",
          c: [["priority", "priorities", "first", "operating", "theatre", "delivery", "rooms", "room"]], b: ["powered", "first", "room"],
          r: "**The operating theatre, the delivery room and the vaccine fridge**[1].", src: [["cou", 2, ["b"]]] },
        { q: "What if the fridge gets too warm?",
          c: [["warm", "hot", "above", "over", "pharmacist", "vials", "vial", "discard", "warming"]], w: 1, b: ["fridge", "vaccine", "temperature", "8"],
          r: "Above 8 °C, the vials are set aside. **The pharmacist decides** what happens to them[1].", src: [["vac", 1, ["c"]]] },
        { q: "How long does the generator run?",
          c: [["run", "running", "tank", "fuel", "autonomy", "diesel"]], w: 1, b: ["long", "generator", "hours", "last"],
          r: "**Eight hours** on a full tank[1].", src: [["cou", 2, ["c"]]] },
        { q: "How much does maintenance cost?",
          c: [["cost", "costs", "price", "fee", "amount", "pay"]], w: 1, b: ["much", "maintenance", "contract", "year", "yearly"],
          r: "**1,200,000 FCFA a year**, parts not included[1].", src: [["con", 3, ["c"]]] },
        { q: "How often is the temperature read?",
          c: [["often", "read", "twice", "times", "record", "check"], ["temperature", "fridge", "refrigerator", "sheet", "vaccine"]], w: 1, b: ["day", "temperature"],
          r: "**Twice a day**, at 8 am and 5 pm[1].", src: [["vac", 1, ["b"]]] },
        { q: "Summarise these three documents.",
          c: [["summarise", "summarize", "summary", "overview", "sum"]],
          r: "In a power cut, the generator starts by itself and powers the operating theatre first[1]. Vaccines stay between 2 °C and 8 °C[2]. The contractor comes within four hours and services the generator every three months[3].", src: [["cou", 2, ["a", "b"]], ["vac", 1, ["a"]], ["con", 3, ["a", "b"]]] }
      ],
      hors: "What paracetamol dose for a child?"
    }
  ]
};
