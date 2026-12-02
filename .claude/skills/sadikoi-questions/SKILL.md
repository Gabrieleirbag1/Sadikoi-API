---
name: sadikoi-questions
description: Génère, réécrit ou corrige des questions bilingues (FR/EN) pour l'appli Sadikoi, où chaque jour le groupe vote pour un de ses membres. Produit un fichier JSON compatible avec l'API (src/data/questions*.json, question_themes*.json). Utilise ce skill dès que l'utilisateur veut de nouvelles questions, un nouveau lot, un nouveau thème, des questions plus hot/drôles/gênantes, corriger la traduction ou le français des questions existantes, ajouter des items/objets aux questions, ou ajouter des questions à vote multiple (« on vote pour tous ceux que ça concerne »), et aussi quand il donne directement une liste de thèmes à ajouter (« ajoute les thèmes nostalgie, avenir… ») — même s'il ne dit pas « skill » ni « JSON ».
---

# Questions Sadikoi

Sadikoi est une appli sociale entre potes. Chaque jour, une question est posée à tout le groupe et chacun vote pour un ou plusieurs membres. La personne qui reçoit le plus de votes gagne l'objet (item) lié à la question. Le public : des adultes francophones (France) de 18 à 35 ans, qui se connaissent bien.

Le premier lot généré avait un français « traduit de l'anglais » (« Qui est vraiment celui/celle qui… », thème « Épicé » pour *Spicy*, etc.). Ce skill existe surtout pour éviter ça : **le français s'écrit en premier, comme à l'oral entre potes ; l'anglais est une adaptation, pas l'inverse.**

## Méthode

1. **Repérer l'existant.** Les questions sont dans `src/data/` (`questions.json` est chargé par l'API via `src/utils.py`, les autres fichiers sont des lots). Lis un échantillon du lot le plus récent pour caler le ton, et note les thèmes déjà présents dans `question_themes*.json`.
2. **Écrire les questions au format compact** (voir plus bas) dans un fichier `.txt` du scratchpad. Ce format est 3 fois plus court que le JSON et le script calcule tout le reste (ids, règles de vote, noms des items), donc moins d'erreurs.
3. **Convertir et vérifier** avec le script fourni :
   ```bash
   python3 .claude/skills/sadikoi-questions/scripts/build_questions.py lot.txt \
     --out src/data/questions_<nom>.json \
     --existing src/data/questions.json \
     --themes src/data/question_themes_<nom>.json
   ```
   - `--existing` (répétable) : fichiers déjà en place. Le script refuse les doublons (sauf avec une question `deprecated`) et numérote à la suite (ou `--start-id N`).
   - Ne renumérote jamais, ne supprime jamais et ne réécris jamais en place une question existante : `question_id` est stocké en base et `src/builder.py` s'en sert pour afficher le texte dans l'historique des groupes. Pour retirer ou modifier une question, voir « Corriger ou retirer des questions existantes ».
   - `--themes` : fichier de thèmes à créer ou compléter. Sans ça, l'API refuse les nouveaux thèmes (`src/group.py`).
   - Le script s'arrête sur la première passe si une règle est violée et liste chaque problème avec sa ligne. Corrige le `.txt` et relance jusqu'à ce qu'il passe.
4. **Relire la langue, chaque langue à part.** L'utilisateur y tient beaucoup : une phrase qui sent la traduction gâche la question, même si l'idée est bonne. Le script attrape les erreurs mécaniques, pas une phrase maladroite. Fais trois passes sur **toutes** les questions du lot, pas un échantillon :
   - **Le français seul**, sans regarder l'anglais : lis chaque phrase comme si tu la disais à voix haute à des potes à l'apéro. Si tu ne la dirais pas telle quelle (ordre des mots, verbe trop écrit, tournure qui calque l'anglais), réécris-la.
   - **L'anglais seul**, sans regarder le français : un Américain de 25 ans doit pouvoir l'envoyer dans un groupe de potes sans que ça sonne traduit. Pas de mot à mot : adapte l'expression (« se taper la honte » → "embarrass yourself", pas "hit the shame"), la référence et le registre (un gros mot français garde un gros mot en anglais).
   - **Les deux côte à côte** : même sens, même niveau d'humour, même mécanique de vote (une question à vote multiple reste ouverte à plusieurs personnes dans les deux langues).
   Applique ensuite la grille de la section 7, et corrige le `.txt` puis relance le script.
5. **Ne pas écraser** un fichier existant sans que l'utilisateur le demande : crée un nouveau fichier et dis-lui comment le brancher (`src/utils.py` charge `questions.json` et `question_themes.json`).

## Corriger ou retirer des questions existantes

Le champ `deprecated` permet de retirer une question sans casser l'historique. Une question `"deprecated": true` reste dans `questions.json` : un groupe qui l'a eue la relit toujours dans son historique, mais elle n'est **jamais** reposée (`is_question_deprecated` dans `src/question.py`, appelée par `is_question_allowed`).

- **Retirer** une question ou un thème : passer `deprecated` à `true`. Ne jamais l'enlever du fichier (c'est ce qui était arrivé aux thèmes complot et entreprise, restaurés en deprecated dans la v11).
- **Changer le texte** (FR ou EN), même légèrement : l'ancienne version garde son id et passe en `deprecated: true` ; la nouvelle version est ajoutée à la fin avec un **id neuf** et `deprecated: false`. Un groupe qui a eu l'ancienne voit donc toujours le texte qu'il a reçu.
- **Changer seulement les réglages** (auto-vote, vote multiple, type, item) sans toucher au texte : modifier en place, même id. Les questions déjà posées gardent leurs réglages, copiés en base.
- Outillage du tri v10 → v11 (à reprendre pour un prochain tri) : un fichier de décisions par thème (`id`, `criteria`, `verdict`, `type`, `multi`, `self_vote`, `self_vote_reason`, `item`, `fr`, `en`), puis un script qui applique les décisions, lance `check` de `build_questions.py` sur tout le lot et produit les entrées deprecated et les ids neufs.

### Grille de tri

Validée par l'utilisateur pour trier un lot existant. Chaque question reçoit un verdict : OK, CORRIGER (réglages ou reformulation de la même idée) ou REMPLACER (question irrécupérable remplacée par une nouvelle, dans le même thème). Dans les deux derniers cas, si le texte change, la règle deprecated ci-dessus s'applique. On ne supprime rien.

**A. Mécanique de vote**
- **A1. Duo sans lien entre les deux.** Un duo n'a de sens que si les deux agissent **ensemble** ou **l'un par rapport à l'autre** : couple, équipe, complices, rivaux, défi entre eux, projet commun. Si chacun le ferait seul de son côté, ce n'est pas un duo.
  - ✗ « Quel duo aurait le plus de chaussettes sales planquées sous le lit ? » (exemple de l'utilisateur), « Quels deux membres auraient eu les pires tenues sur la photo de classe ? », « Quelle paire cacherait des billets sous son matelas ? », « Quel duo deviendra le plus riche ? »
  - ✓ « Quel binôme se couvrirait mutuellement pour des absences ? », « Quel duo ouvrirait un bar ensemble et le coulerait en six mois ? », « Quel tandem ferait un concours de shots jusqu'à oublier son propre prénom ? »
  - Correctif : passer en solo (souvent `+`, sans superlatif) ou réécrire avec un vrai lien.
- **A2. Vote multiple sur un rôle unique** : « Road trip sans GPS : qui nous fait faire 200 km dans le mauvais sens ? » (un seul conducteur), « Qui finit toujours par faire les équipes ? ». Retirer `+` ou reformuler.
- **A3. Aveu partagé posé en solo** (« Qui a déjà oublié de couper son micro… ») : passer en `+`.
- **A4. Pas de réponse par vote** : deux réponses, oui/non, cible hors du groupe, « quelqu'un » ambigu, ou renvoi à une autre question (« Même émission, autre question : … »).

**B. Auto-vote** (voir « Voter pour soi », section 3)
- **B1.** Coupé sans raison stricte : rouvrir.
- **B2.** Ouvert alors que la question sert à balancer un pote : couper (`!a`).
- **B3.** Duo coupé sans raison : rouvrir.
- **B4.** Question « toi » incohérente.

**C. Sens et qualité**
- **C1.** Phrase bancale ou absurde. **C2.** Doublon d'idée, y compris dans un autre thème (« Qui sera millionnaire avant 40 ans ? » existe déjà dans argent). **C3.** Question plate. **C4.** Mauvais thème ou item incohérent. **C5.** Français traduit, ou anglais qui ne dit pas la même chose.

Pour un lot de 2 000 questions, répartis les thèmes entre 5 agents qui lisent ce SKILL.md et la grille, puis **contre-vérifie toi-même** les duos restants et les auto-votes coupés : au premier tri, les agents en avaient laissé passer.

## Thèmes proposés par l'utilisateur

Quand l'utilisateur donne une liste de thèmes (« ajoute ces thèmes : nostalgie, avenir, travail… »), crée-les directement avec leurs questions, sans lui demander de confirmer ni lui proposer d'options. C'est lui qui choisit les thèmes ; la règle « réutilise un id existant » de la section 4 ne sert qu'à éviter les collisions d'id.

- **L'id existe déjà** dans un `question_themes*.json` (comparaison en snake_case sans accent) : ajoute les nouvelles questions sous ce même id, avec les mêmes noms FR/EN. L'API identifie un thème par son id, donc deux thèmes avec le même id entreraient en collision.
- **L'id n'existe pas** : crée le thème avec le mot de l'utilisateur (au singulier, en snake_case, sans accent : « entreprises » → `entreprise`), même s'il ressemble à un thème existant (avenir / futur, travail / boulot). Lis alors les questions du thème voisin et choisis un angle différent : par exemple futur = célébrité, Mars, prédictions ; avenir = vie d'adulte concrète (appart, mariage, enfants, impôts).
- **« a/b »** (« ecole/etudes ») désigne un seul thème qui couvre les deux sujets : prends l'id existant s'il y en a un, sinon le premier mot.
- Le nom EN ne doit pas reprendre celui d'un thème existant (futur s'appelle déjà *Future*, donc avenir devient *What's Next*).
- Volume par défaut : 40 questions par thème, plus 20 à 30 questions à vote multiple (section 3), sauf si l'utilisateur donne un autre chiffre.
- Mets tous les thèmes dans un seul `.txt` et un seul lot. Le fichier `--themes` contient aussi les thèmes réutilisés, pour que le lot soit complet à lui seul.
- Dans le compte rendu, sépare les thèmes créés des thèmes complétés, et signale chaque thème proche d'un thème existant.

## Format compact

```
# soiree|Soirée|Party
s H|Qui serait le premier à vomir en soirée ?|Who'd be the first to throw up at a party?
d P|Quel duo finirait par se pécho après une soirée trop arrosée ?|Which two would end up hooking up after a few too many drinks?
s! B|Qui viendrait te chercher à 4h du mat sans poser de questions ?|Who'd come pick you up at 4 a.m., no questions asked?
y!a T|Qui est la balance du groupe ?|Who's the snitch of the group?
s!e B|Qui est le pote le plus fiable du groupe ?|Who's the most reliable friend in the group?
r V|Classe le groupe du plus sobre au plus bourré en fin de soirée.|Rank the group from soberest to drunkest by the end of the night.
s+ K|Qui a déjà quitté une soirée sans dire au revoir à personne ?|Who here has ever left a party without saying bye to anyone?
```

- `# id|Nom FR|Nom EN` ouvre un thème ; les lignes suivantes en font partie.
- Ligne de question : `<type><!?><+?> <item>|<français>|<anglais>`.
- Types : `s` solo, `d` duo, `r` ranking, `c` scenario, `t` trap, `y` dynamique.
- `!`, `!a` ou `!e` après le type passe `enableSelfVote` à `false`, avec sa raison : `!` la question parle de « toi », `!a` accusation, `!e` éloge. **Par défaut, voter pour soi est permis**, duos compris. Chaque `!` doit avoir une de ces trois raisons : voir « Voter pour soi » dans la section 3.
- `+` après le type (`s+`, `c+`, `t+`, `y+`, combinable avec `!` : `s+!`, `s+!a`, `s+!e`) en fait une question à vote multiple : `enableMultipleVoting: true`, `voteNumberLimit: 0`. Interdit sur `d` et `r`, qui sont déjà multiples.
- Item : la lettre du tableau des items (ou son id complet).

## 1. Langue

### Français : à faire
- Registre oral, familier mais correct : « en soirée », « bourré », « galérer », « flipper », « se griller », « se taper la honte », « balancer », « pécho », « radin », « relou ».
- Des phrases courtes et directes, une idée par question.
- Garder en anglais les mots que les Français utilisent tels quels : crush, date, ghoster, stalker, cringe, flex, red flag, toxic, story, DM, like, follower, screen, nude, body count, plan cul, after, bad buzz, binge-watcher, prank, fake, random, wtf, spoiler, gaming, hot.
- Références françaises : Koh-Lanta, Top Chef, Pékin Express, Les Marseillais, Qui veut gagner des millions, Carrefour, Leboncoin, Blablacar, Pronote, le bac, la fac, l'apéro, le brunch du dimanche.

### Français : à éviter
- **Les calques de l'anglais**, qui trahissent une traduction :
  - « Qui est vraiment celui/celle qui… » (*who really…*) → « Dans le groupe, c'est qui qui… ? », ou simplement « Qui… ? »
  - « Qui est le plus susceptible de… » (*most likely to*) → « Qui a le plus de chances de… », « Qui serait le premier à… »
  - « Qui tremblerait / transpirerait le plus » → « Qui flipperait le plus », « Qui serait le plus mal »
  - « Qui serait le plus choquant dans… » → un verbe concret : « Qui aurait les pires révélations au « Je n'ai jamais » ? »
  - « (vraiment) » ou « (pour de vrai) » en fin de phrase
  - Les thèmes traduits mot à mot : « Hot » ou « Coquin », pas « Épicé »
- **L'écriture inclusive** (« celui/celle », « le/la », « (e) », « il/elle », « ·e ») : illisible à l'oral. Préfère une tournure sans genre : un verbe (« Qui passe sa vie à… »), un mot épicène (« la personne la plus… », « le boulet », « la balance », « la star »). Sinon, masculin générique.
- **Les gabarits répétés** : dans un même thème, pas plus de 3 questions qui commencent par les mêmes 3 mots. Les pistes du tableau des types sont des idées, pas des modèles à recopier.

### Exemples (mauvais → bon)
- « Qui est vraiment celui/celle qui stalke le plus sur Instagram ? » → « Qui passe ses soirées à stalker des inconnus sur Insta ? »
- « Qui formerait le duo le plus commère du groupe ? » → « Quel duo balancerait tous les potins du groupe en moins d'une heure ? »
- « Qui formerait le duo qui finirait ensemble un soir de soirée arrosée ? » → « Quel duo finirait par se pécho après une soirée trop arrosée ? »
- « Qui est le plus intelligent du groupe (vraiment) ? » → « Qui est le vrai cerveau de la bande ? »
- « Qui est vraiment le/la fayot(e) du groupe ? » → « Qui était le chouchou des profs ? »
- « Et si tout le monde recevait le screenshot de toutes tes conversations, qui transpirerait le plus ? » → « Si toutes vos conversations étaient balancées dans le groupe, qui serait le plus dans la merde ? »

### Anglais
- Anglais américain courant, ton entre amis : "Who'd be the first to…", "Who's most likely to…", "Which two…".
- Adapter les références : Top Chef → MasterChef, Koh-Lanta → Survivor, Pékin Express → The Amazing Race, Carrefour → Walmart, Leboncoin → Facebook Marketplace, € → $.
- Pas de calque du français non plus (pas de "Dunce Cap of Shame", pas de "a jerk like a table").

### Orthographe
- Français : espace avant `?`, `!`, `:`, `;` ; guillemets « » ; élisions correctes (« s'ils », jamais « si ils »).
- Anglais : pas d'espace avant la ponctuation ; guillemets droits "…".
- Les questions `ranking` finissent par un point (« … classe-nous. »), les autres par `?`.

## 2. Ton

- Fun, décalé, un peu gênant, révélateur de la personnalité.
- Des scénarios concrets : un lieu, un moment, un enjeu.
- Parfois incriminant, mais jamais méchant envers un physique, une origine, une religion ou une orientation sexuelle : le but est de rire ensemble, pas d'humilier quelqu'un. Exception : le thème `trash` (voir plus bas), où les vannes sur le physique et la méchanceté sont voulues.
- Le sexe et les questions osées sont autorisés (adultes), plutôt dans le thème `hot` ; le vulgaire et le cru vont dans `trash`.

Exemples du bon ton : « On doit tous faire un numéro dans un spectacle de talents : qui irait le plus loin ? », « Qui serait le pire coloc du groupe ? », « Qui se ferait éliminer en premier à Koh-Lanta ? », « Qui cache un secret que personne ici ne connaît ? »

### Originalité
L'utilisateur trouve plates les questions trop attendues. Avant d'écrire un thème, liste pour toi les 10 idées qui viennent en premier (pour `crado` : douche, pets, frigo, chaussettes…). Écarte-les, ou prends-les par un détail précis et inattendu :
- plat : « Qui pue des pieds ? » ; original : « Qui renifle ses chaussettes pour savoir si elles sont encore mettables ? »
- plat : « Qui est le plus sale ? » ; original : « Qui garde ses rognures d'ongles dans une boîte, « au cas où » ? »

Un bon test : la question fait rire, ou crier « beurk », dès la lecture. Une question juste mais neutre ne suffit pas.

### Ton par thème
Le registre peut descendre jusqu'au familier, voire à l'enfantin, quand le thème s'y prête : vocabulaire de cour de récré (prout, crotte, morve, pipi, « beurk », « trop dégueu »), souvenirs d'enfance gênants, défis débiles, soirées pyjama. Ce registre est attendu pour `crado` et convient aussi à `absurde` et `nostalgie`. Les limites ne changent pas : rien sur le physique, l'origine, la religion ou l'orientation sexuelle. Le dégoût porte sur des situations et des habitudes, pas sur le corps de quelqu'un.

### Thème `trash` : vulgaire et méchant
L'utilisateur a validé un thème où les questions sont vulgaires et méchantes, pour des groupes qui aiment se clasher. Il est désactivé par défaut (`checked: false`), comme `hot`, et chaque groupe choisit de l'activer.
- Autorisé, et même attendu : les gros mots (connard, bite, baiser, se branler, langue de pute, « s'en battre les couilles »), le sexe cru (pire coup, MST, simuler, plans cul), les vannes sur le physique (« Qui a la plus petite bite du groupe ? », « Qui a une haleine à tuer un pigeon ? ») et les accusations bien méchantes (« Qui est le plus gros connard de la bande ? », « Qui ferait le pire parent du monde ? »).
- Pas de questions molles ni politiquement correctes : une question trash doit piquer. Si elle passerait aussi dans `hot` ou `amitie`, elle n'est pas assez trash.
- Toujours interdit, même ici : les vannes sur l'origine, la religion, l'orientation sexuelle ou un handicap, parce que ce n'est plus du clash entre potes mais de l'insulte discriminatoire. Interdit aussi : ce qui banalise un crime grave contre quelqu'un (revenge porn, violences sexuelles, violences sur enfant).
- L'anglais suit le même niveau : "dick", "asshole", "worst lay", "jerks off", "talk shit". Pas d'euphémisme.
- Avec ce thème, l'appli doit être classée 17+ (App Store) / 18+ (Google Play) : signale-le si l'utilisateur prépare une publication.

## 3. Types de questions

Le type décrit la **mécanique de vote**, le thème décrit le **sujet** : ce sont deux choses indépendantes.

| type | code | Vote | Pistes de formulation FR |
|---|---|---|---|
| solo | `s` | 1 personne | « Qui serait le premier à… », « Qui a le plus de chances de… », « Qui ferait le pire… » |
| duo | `d` | 2 personnes | « Quel duo… », « Quels deux membres… », « Qui ferait la pire équipe pour… », « Quel binôme… » |
| ranking | `r` | classement de tous | « Classe le groupe du plus… au plus… », « Range tout le monde selon… », « Du… au…, classe-nous. » |
| scenario | `c` | 1 personne | « On part tous à… : qui… ? », « Le groupe est coincé dans… : qui… ? » |
| trap | `t` | 1 personne | « Qui oserait… », « Qui n'hésiterait pas à… », « Qui serait prêt à… », « Qui pourrait… sans remords ? » |
| dynamique | `y` | 1 personne | « Qui est le … de la bande ? », « Qui joue le rôle de… », « Dans le groupe, c'est qui qui… ? » |

Répartition conseillée : environ 25 % solo, 20 % duo, 10 % ranking, 15 % scenario, 15 % trap, 15 % dynamique.

**Types désactivés** : avant d'écrire, lis `DISABLED_QUESTION_TYPES` dans `src/question.py`. Un type qui y figure n'est jamais posé à un groupe (en ce moment `ranking`, faute d'interface de vote et de score). N'en génère pas et répartis sa part entre les autres types. L'avertissement « ranking = 0 % » du script est alors normal.

Chaque question doit se résoudre par un vote pour des membres du groupe. À éviter : les questions à deux réponses (« qui donne les ordres et qui obéit ? »), les questions oui/non et celles qui visent quelqu'un hors du groupe.

Règles de vote, appliquées par le script : solo, scenario, trap et dynamique → `enableSelfVote: true`, `enableMultipleVoting: false`, `voteNumberLimit: 1` (avec `+` : `true`, `true`, `0`) ; duo → `true`, `true`, `2` (le votant peut se mettre dans le duo) ; ranking → `true`, `true`, `0` (illimité). `canWrite` vaut toujours `false` (`true` voudrait dire réponse libre en texte au lieu d'un vote, cf. `src/question.py`).

### Voter pour soi (`!`, `!a`, `!e`)

Par défaut, `enableSelfVote` vaut `true` : se désigner soi-même est un aveu ou de l'autodérision, et ça fait partie du jeu. L'utilisateur trouve incohérente une question où l'on ne peut pas voter pour soi sans raison visible (exemple : « Quel duo finirait par se pécho après une soirée trop arrosée ? » doit rester ouvert à soi). **Sois rigide** : l'utilisateur l'a redemandé après le tri v11, où 171 coupures ont été rouvertes. On coupe l'auto-vote seulement pour une de ces trois raisons, au sens strict, à noter dans l'en-tête. Dans le doute, l'auto-vote reste ouvert.

| marque | raison | pourquoi couper | exemples |
|---|---|---|---|
| `!` | **toi** : la question vise celui qui vote | se désigner n'a aucun sens | « Qui *te* dit la vérité… », « Quels deux membres *tu* prendrais en coloc ? », « Qui *nous* manquerait le plus… » |
| `!a` | **accusation** : on reproche une faute envers ses proches ou le groupe (trahison, mensonge, coup bas, radinerie, hypocrisie, infidélité, égoïsme qui coûte aux autres) | se désigner permettrait d'esquiver : la question existe pour balancer quelqu'un | « Qui est la balance du groupe ? », « Qui pourrait coucher avec l'ex d'un pote ? », « L'addition arrive : qui part aux toilettes pile à ce moment-là ? », la plupart des vannes de `trash` |
| `!e` | **éloge**, au sens étroit : loyauté, soutien ou bonne action **envers un pote ou le groupe** | se désigner reviendrait à se lancer des fleurs sur sa valeur d'ami | « Qui est le pilier du groupe ? », « Qui est le coffre-fort du groupe ? », « Un pote est à découvert : qui lui prête de l'argent sans poser de questions ? », « Un membre se blesse : qui le porte sur son dos ? » |

Ne sont **pas** des raisons, l'auto-vote reste ouvert :
- les gaffes, manies et petits défauts qu'on avoue en riant : « Qui serait le premier à vomir ? », « Qui annule toujours au dernier moment ? », « Qui fait la gueule quand on ne l'invite pas ? » ;
- les aveux de faits vécus, même peu glorieux, surtout à vote multiple : « Qui a déjà lu les messages de quelqu'un pendant qu'il était aux toilettes ? » (en solo, « Qui a déjà menti au groupe sur un truc important ? » reste une accusation : elle ne vise qu'une personne) ;
- les crimes de fiction ou contre des inconnus, propres aux thèmes `mechant` et `illegal` : « Quel duo réussirait le braquage parfait ? », « Qui serait capable de partir d'un resto sans payer ? » ;
- les rôles et habitudes qu'on constate, même positifs : « Qui gère les comptes sur Tricount ? », « Qui paye toujours sa tournée ? », « Qui joue toujours le pote sobre qui ramène tout le monde ? » ;
- les compétences concrètes et les défis : « Qui saurait faire du feu sans briquet ? », « Qui sait faire une vraie mayonnaise maison ? » ;
- les duos de complicité, de drague ou de couple imaginaire : le votant peut se mettre dedans ;
- les « meilleurs » parodiques ou absurdes : « Qui ferait le meilleur méchant de film ? », « Qui gagnerait un concours de rots ? » ;
- **les talents, l'intelligence et la culture** : « Qui est le meilleur aux jeux de société ? », « Quiz au bar : qui répond à toutes les questions ? », « Qui est l'encyclopédie vivante du groupe ? », « Qui serait le meilleur pour écrire un roman érotique ? » ;
- **la réussite et les prédictions** : « Qui deviendra célèbre ? », « Qui sera millionnaire avant 40 ans ? », « Qui finira président de la République ? », « Réunion des anciens : qui a le mieux réussi ? » ;
- **la séduction** : « Qui pécho le plus facilement en boîte ? », « Qui sont les séducteurs de la bande ? » ;
- **les rôles de leader ou de héros** : « Qui est le leader naturel en cas de crise ? », « Qui serait le héros si notre groupe était un film ? » ;
- **les duos d'éloge** (« Quel duo gagnerait Top Chef ? », « Quel duo ferait les meilleurs parents ? ») : le votant peut se mettre dans le duo ;
- dans `trash`, les vannes de tête de turc, sur le physique ou au lit (« Qui a la plus petite bite du groupe ? », « Qui est le pire coup du groupe ? », « le boulet qu'on invite par pitié », « Qui ferait le pire parent du monde ? ») : c'est de l'autodérision, pas une faute envers les proches. L'utilisateur a choisi le cas par cas : seules les vraies accusations (connard, faux-cul, langue de pute, draguer la mère d'un pote) restent coupées.

Le test : si je me désigne, est-ce que j'avoue un truc drôle (garder `true`), est-ce que j'esquive le fait de balancer un pote (`!a`) ou est-ce que je me jette des fleurs sur ma loyauté envers les autres (`!e`) ? Se vanter d'un talent, d'une réussite ou de son succès en drague, c'est de l'autodérision : ça reste ouvert.

Les rankings gardent toujours `true` : tout le monde est classé, soi compris (le script refuse `!` sur un `r`). Le script prévient quand `!` est mis sans « te/toi/ton », et signale les questions où l'auto-vote reste ouvert alors qu'elles contiennent un mot d'accusation ou d'éloge (« balance », « trahir », « le meilleur », « pilier »…). Ces avertissements sont des indices à relire, pas des règles : un « meilleur » parodique reste à `true`.

`enableSelfVote` est copié en base quand une question est donnée à un groupe (`build_question_model` dans `src/builder.py`) : modifier le JSON ne change pas les questions déjà posées, qui gardent l'ancienne valeur.

### Questions à vote multiple (`+`)

Chaque thème doit avoir **20 à 30 questions à vote multiple** qui ne sont ni des duos ni des rankings : des solo, scenario, trap ou dynamique où chacun coche **tous les membres concernés** (au moins un, sans maximum). Quand tu crées un thème, ajoute-les en plus des 40 questions ; quand tu complètes un thème qui n'en a pas encore, ajoute-en 20 à 30. Compte les questions existantes avec `enableMultipleVoting: true` hors `duo`/`ranking` pour savoir où on en est.

Comment ça marche : l'API accepte un ou plusieurs membres (`voteNumberLimit: 0`), l'appli affiche « plusieurs choix possibles » et chaque membre coché reçoit une voix. Celui qui est le plus coché gagne l'item. Pas besoin d'écrire « (plusieurs réponses possibles) » dans la question.

La question doit donc pouvoir concerner **plusieurs personnes à la fois** :
- Bonnes mécaniques : les aveux (« Qui a déjà… », « Qui n'a jamais… »), les camps (« Qui fait partie de la team… »), les capacités (« Qui serait capable de… », « Qui tiendrait… »), les scénarios où plusieurs finissent pareil (« … : qui est encore debout à 6 h ? »).
- À proscrire : tout ce qui désigne une seule personne. Pas de superlatif (« le plus », « le premier », « le pire », « le meilleur », « le seul »), pas de rôle unique (« le chef », « la balance », « le boulet de la bande »). Le script refuse ces formes, en français comme en anglais ("the most", "the first", "most likely").
- Formulations : « Qui a déjà… ? », « Lesquels d'entre nous… ? », « Qui, ici, … ? », « Qui sont les … de la bande ? », « Qui fait partie de la team « … » ? », « Qui pourrait… ? ». En anglais : "Who here has ever…?", "Which of us…?", "Who's on team…?", "Who could…?". La règle des 3 mêmes débuts par thème s'applique aussi : varie.
- `enableSelfVote` reste en général à `true` : se cocher soi-même fait partie du jeu (c'est un aveu). Les mêmes raisons que plus haut s'appliquent : `!` (toi), `!a` (« Qui sont les manipulateurs de la bande ? »), `!e` (« Qui sont les potes sur qui on peut compter ? »).
- Répartition conseillée parmi elles : environ 35 % solo, 25 % scenario, 20 % trap, 20 % dynamique. Un lot qui ne contient que des `+` déclenche des avertissements de répartition (duo = 0 %) : c'est normal.

Exemples (mauvais → bon) :
- « Qui est le plus en retard de la bande ? » (une seule personne) → « Qui est déjà arrivé à un rendez-vous avec plus d'une heure de retard ? »
- « Qui serait le premier à pleurer devant Titanic ? » → « Qui a déjà pleuré devant un dessin animé, adulte ? »
- « Qui est le chef de la team couche-tard ? » → « Qui sont les couche-tard de la bande ? »

## 4. Thèmes

Un `id` en snake_case sans accent, un nom FR et un nom EN naturels. Le lot de référence est `questions_v11.json`, copié dans `questions.json` : 2 282 entrées, dont 2 060 actives et 222 `deprecated`. Les deprecated sont les 130 questions complot et entreprise restaurées (ids 251 à 300 et 1081 à 1200) et les 92 anciennes versions remplacées au tri v11. Les nouvelles versions de ces questions portent les ids 2191 à 2282. La v11 reprend la v10 (ids 1 à 2190 ; les ids 1441 à 1940 sont les 500 questions à vote multiple, 20 par thème ; les ids 1941 à 2190 sont les 250 questions qui parlent de « toi », 10 par thème ; la v10 reprend la v9 en appliquant les règles d'auto-vote de la section 3), triée avec la grille ci-dessus (duos sans lien, auto-vote strict). Ses thèmes : soiree, boulot, ecole, mechant, loisirs, et_si, hot (Hot / Spicy), voyage, argent, reseaux, amour, famille, survie, absurde, amitie, futur, bouffe, sport, secrets, nostalgie (Throwback), avenir (What's Next), travail (Jobs : tous les métiers, pas seulement le bureau), illegal (Illégal et dangereux / Living Dangerously), crado (Crado / Gross, 80 questions), trash (Trash / Savage, 80 questions, désactivé par défaut). Les thèmes complot et entreprise sont retirés (questions en `deprecated`, absents de `question_themes.json`) : ne les recrée pas sans que l'utilisateur le demande. Réutilise un id existant quand le sujet correspond, plutôt que d'en créer un quasi identique.

Dans le fichier de thèmes, `checked` indique si le thème est activé par défaut ; le script le met à `false` pour `hot` et `trash` (`THEMES_OFF_BY_DEFAULT` dans le script) et à `true` pour les autres.

## 5. Items

Il y a exactement 12 items et le jeu en dépend (`item_name.id` est stocké en base). La liste de référence côté backend est `src/data/items.json` (id, noms FR/EN, description) ; elle doit rester identique à `ITEMS` dans `scripts/build_questions.py`. N'en invente pas et ne change pas leurs id. Le sens est volontairement large pour qu'un même objet couvre beaucoup de questions. Répartis-les à peu près équitablement ; `P` est souvent sous-représenté, pense à l'utiliser pour l'amour et la drague.

| code | id | fr | en | Pour quelles questions |
|---|---|---|---|---|
| L | cape_leader | Cape du Leader | Leader's Cape | chef, organisateur, celui qui décide |
| H | bonnet_honte | Bonnet de la Honte | Dunce Cap | gaffe, honte, échec, ridicule |
| T | masque_traitre | Masque du Traître | Traitor's Mask | trahison, mensonge, manipulation |
| B | bouclier_loyal | Bouclier de la Loyauté | Shield of Loyalty | fidélité, soutien, ami fiable |
| C | torche_chaos | Torche du Chaos | Torch of Chaos | bordel, folie, imprévisible |
| E | etoile_destin | Étoile du Destin | Star of Destiny | réussite, avenir, célébrité |
| G | lunettes_genie | Lunettes du Génie | Genius Glasses | intelligence, débrouillardise, talent |
| K | cle_secrets | Clé des Secrets | Key of Secrets | secrets, double vie, mystère |
| P | coeur_passion | Cœur de la Passion | Heart of Passion | amour, séduction, sexe |
| D | couronne_drama | Couronne du Drama | Drama Queen Crown | drama, ego, jalousie, réaction excessive |
| V | trophee_vice | Trophée du Vice | Trophy of Vice | excès, addictions, plaisirs coupables |
| M | micro_verite | Micro de la Vérité | Mic of Truth | franchise, cash, sans filtre |

## 6. Format JSON produit

Le script produit des entrées de cette forme, celle lue par `src/builder.py` :

```json
{
  "question_id": 1,
  "content": { "fr": "Qui serait le premier à vomir en soirée ?", "en": "Who'd be the first to throw up at a party?" },
  "type": "solo",
  "theme": { "id": "soiree", "fr": "Soirée", "en": "Party" },
  "enableSelfVote": true,
  "enableMultipleVoting": false,
  "voteNumberLimit": 1,
  "canWrite": false,
  "item_name": { "id": "bonnet_honte", "fr": "Bonnet de la Honte", "en": "Dunce Cap" },
  "deprecated": false
}
```

Si l'utilisateur veut un JSON sans passer par le script (par exemple pour coller dans un autre outil), respecte exactement ces champs : l'API plante sur `item` au lieu de `item_name`, ou sur un `theme` sans `id`.

## 7. Relecture finale

Avant de rendre le lot, relis les questions et corrige celles où l'un de ces points est vrai :
1. Un Français de 25 ans ne dirait pas cette phrase à ses potes.
2. On dirait une traduction de l'anglais.
3. On ne peut pas y répondre en votant pour un membre (ou deux pour un duo), ou bien, pour une question à vote multiple, elle ne concerne qu'une seule personne.
4. L'anglais ne dit pas la même chose, ou sonne comme du français traduit.
5. La question ressemble trop à une question déjà présente dans le lot ou dans les fichiers existants (même idée reformulée).
6. L'auto-vote est coupé sans une des trois raisons au sens strict (toi, accusation, éloge de loyauté envers un pote), ou laissé ouvert sur une question qui sert à balancer quelqu'un.
7. C'est un duo alors que les deux n'agissent ni ensemble ni l'un par rapport à l'autre (critère A1 de la grille).
