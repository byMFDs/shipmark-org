# Politique de confidentialité

Dernière mise à jour le 21 novembre 2026.

Traduction fournie à titre indicatif ; la version anglaise prévaut.

Cette page explique ce que {{ site_name }} conserve à votre sujet, pourquoi, pendant combien de temps, et ce que vous pouvez faire à ce sujet. Elle décrit ce que le site fait réellement.

## Qui est responsable {#controller}

Exploitant de {{ site_name }} et responsable du traitement de vos données : **{{ legal_operator_name }}**.
Questions ou demandes : [{{ legal_contact_email }}](mailto:{{ legal_contact_email }}).

## Ce que nous conservons et pourquoi {#data}

**Lorsque vous vous connectez avec GitHub.** GitHub nous transmet :

- l’identifiant de votre compte, votre login, votre nom, votre bio, le lien de votre avatar et les autres champs publics de votre profil GitHub ;
- les adresses e-mail de votre compte GitHub.

Nous ne demandons à GitHub que deux autorisations : `read:user` et `user:email`. Par votre compte, nous n’avons jamais accès à vos dépôts, ni privés ni publics. Nous ne gardons pas votre jeton d’accès GitHub après la connexion. Ces données nous servent à créer votre compte et à vous reconnaître la fois suivante (exécution de notre accord avec vous). Votre login GitHub est mis à jour à chaque connexion, afin que votre profil renvoie toujours vers votre compte GitHub actuel.

**Votre profil.** Nom d’utilisateur, nom affiché, phrase d’accroche, « À propos », localisation, un statut (par exemple « Ouvert aux offres »), jusqu’à 10 compétences, jusqu’à 6 liens, les projets épinglés et votre langue. Tout sauf le nom d’utilisateur est facultatif. Le nom affiché et « À propos » reprennent d’abord votre nom et votre bio GitHub ; vous pouvez les modifier ou les retirer dans les Réglages. Nous enregistrons aussi l’adresse de votre image GitHub, uniquement pour que « Utiliser mon image GitHub » puisse la copier ; elle n’est jamais affichée. Votre nom d’utilisateur, nom affiché, phrase d’accroche, « À propos », localisation, statut, compétences, liens, projets épinglés, identifiant GitHub et le mois de votre inscription sont **publics**.

**Photo de profil et couverture.** Vous pouvez envoyer une photo et une image de couverture large, ou copier une fois votre image GitHub. Chaque image est réencodée (la photo en 512×512, la couverture en 1500×500), ce qui supprime les métadonnées cachées comme la position GPS, reçoit un nom de fichier aléatoire et est stockée dans notre stockage : les pages ne chargent jamais votre photo depuis GitHub. Les deux sont **publiques**. Quand vous en retirez ou remplacez une, ou supprimez votre compte, le fichier est supprimé ; des copies restent dans les sauvegardes jusqu’à 14 jours. Sans photo, vos initiales sont affichées.

**Votre adresse e-mail.** Elle est conservée avec votre compte et n’est visible que par notre équipe. Elle n’est jamais affichée sur le site. Tant que les notifications par e-mail sont désactivées sur le site, le seul e-mail qu’il envoie est un avis à notre équipe au sujet d’un message au support. Quand elles sont activées, nous vous envoyons à cette adresse (ou à une autre que vous confirmez dans Réglages → Notifications) les e-mails décrits plus bas dans « E-mails de notre part ». Nous l’utilisons aussi pour vous contacter au sujet de votre compte, d’un signalement ou d’un message au support.

**Vos projets.** Tout ce que vous saisissez : nom, accroche, description, liens, étiquettes, les outils d’IA que vous dites avoir utilisés (affichés comme déclarés par l’auteur), captures d’écran et entrées du journal de développement. Les projets publiés sont publics ; les brouillons ne sont visibles que par vous et notre équipe. Les captures d’écran sont réencodées lors de l’envoi, ce qui supprime les métadonnées cachées comme les informations sur l’appareil photo ou la position GPS.

Vous pouvez publier les détails de la création de votre projet : le problème résolu, l’usage de l’IA, la principale difficulté et la durée de développement. Nous indiquons que ces informations sont déclarées par vous. Nous conservons le nombre total de commits de la branche par défaut et la date de vérification pour afficher la part liée à votre compte GitHub. Si l’équipe met un projet en avant, nous enregistrons cette sélection et sa date. Nous mettons en cache les images de partage créées à partir de données publiques du projet et du profil. Ces fichiers sont supprimés avec le projet ou le compte.

**Contrôles de preuve.** Pour attribuer des poinçons, nous contrôlons nous-mêmes les faits (notre intérêt légitime à montrer des preuves fiables) :

- *Repo owner :* nous interrogeons l’API publique de GitHub sur le dépôt que vous liez, et nous le contrôlons de nouveau chaque semaine. La liste des autres contributeurs sur GitHub est lue pendant le contrôle et n’est pas conservée. Nous conservons :
    - son identifiant, l’identifiant du compte de son propriétaire, s’il vous appartient, sa date de création et son champ Website ;
    - le premier commit de son historique (identifiant et date) ;
    - votre nombre de commits, les dates de votre premier et de votre dernier commit, et le nombre de semaines avec vos commits ;
    - l’état d’une vérification manuelle, quand elle est nécessaire ;
    - si le fichier de vérification a été trouvé, quand vous l’utilisez pour le dépôt d’une organisation.
- *Domain verified :* nous consultons les enregistrements DNS du domaine de votre projet ou récupérons sa page pour y trouver votre jeton de vérification.
- *Steady :* nous interrogeons l’adresse de votre projet toutes les quelques heures et conservons si elle a répondu et à quelle vitesse. Ces contrôles sont conservés **90 jours**.

Les résultats sont affichés sur la page publique de votre projet.

**Abonnements et mentions J’aime.** Nous conservons les personnes que vous suivez et les projets que vous aimez. Les autres ne voient que les totaux, pas les listes.

**Signalements et modération.**

- Si vous signalez un projet, un profil ou une entrée du journal de développement, nous conservons le motif et les détails que vous écrivez.
- Les signalements sont vus par les modérateurs (les personnes avec le badge de modérateur) et l’équipe. Pour décider, ils voient aussi le contenu signalé et l’historique de la personne signalée sur {{ site_name }} : sa date d’arrivée, ses sanctions passées, les autres signalements la concernant et ses projets retirés. Les pages de modération n’affichent pas d’adresses e-mail.
- La personne signalée n’apprend jamais qui l’a signalée.
- Quand les modérateurs agissent, nous conservons la décision et son motif. Un projet retiré garde son contenu et le motif (seuls vous, les modérateurs et l’équipe le voient). Les champs du profil effacés (photo et couverture, accroche et « À propos », ou liens) sont supprimés. Les mises en sourdine et les bannissements sont conservés avec leur motif, leur début et leur fin.
- Vous voyez le motif dans un avis sur le site, que nous gardons jusqu’à la suppression de votre compte. Les décisions vous concernant et ces avis figurent dans « Télécharger mes données ».
- Pour contester une décision, écrivez à [{{ contact_email }}](mailto:{{ contact_email }}).

**Communauté.** Quand vous publiez dans la communauté, nous conservons :

- vos fils : rubrique, titre, texte, dates, et si un fil a été modifié, épinglé, verrouillé ou retiré ;
- vos réponses : texte et le message auquel elles répondent ;
- les images que vous joignez. Elles sont réencodées comme les captures d’écran : les métadonnées cachées comme la position GPS sont supprimées, les noms de fichiers sont aléatoires, et nous gardons une copie jusqu’à 1600 px et une vignette de 640 px dans notre stockage.

Les messages, leurs images, leur nombre de votes et votre nom d’utilisateur sur ceux-ci sont **publics**. Nous conservons aussi vos votes ; personne ne voit qui a voté pour quoi, ni sur le site ni dans l’administration.

Quand vous supprimez un message, son texte et ses images sont supprimés aussitôt. Le titre d’un fil reste tant que des réponses d’autres personnes se trouvent dessous, et s’affiche comme « [supprimé] ». Quand les modérateurs retirent un message, ses images sont supprimées aussitôt et son texte est conservé avec le motif, visible seulement par vous, les modérateurs et l’équipe. Les modérateurs voient les messages signalés avec l’historique de leur auteur, comme pour les autres signalements.

**Notifications de réponses.** Quand quelqu’un répond à votre fil ou à votre réponse, nous conservons une notification pour vous (quelle réponse, quand, et quand vous avez ouvert la liste), ainsi que l’heure de la plus récente non lue, pour que le menu puisse afficher une marque. Vous seul les voyez. Elles sont supprimées après **90 jours**, ou avec votre compte. Nous ne les envoyons jamais par e-mail.

**Contournement d’un bannissement.** Quand un compte est banni, nous conservons une empreinte à sens unique, salée, de son identifiant GitHub (jamais l’identifiant lui-même), avec le motif et la date de fin. Elle sert uniquement à reconnaître le même compte GitHub s’il se réinscrit pendant le bannissement. Elle est supprimée quand le bannissement prend fin ou est levé, y compris si le compte banni a été supprimé entre-temps.

**Acceptation des Conditions.** Nous conservons la version des Conditions que vous avez acceptée et la date.

**Journal d’audit.** Nous tenons un registre interne des changements de poinçons, des actions de modération et des suppressions de comptes, afin de pouvoir vérifier les décisions plus tard. Seule notre équipe peut le consulter.

**Journaux de l’application.** Nos journaux applicatifs contiennent la méthode de requête, une route dont les données sont masquées, le statut, la taille et la durée de réponse, ainsi que des erreurs expurgées. Ils ne contiennent ni adresses IP, ni informations du navigateur, ni noms d’utilisateur, ni paramètres de requête, ni contenu de formulaires.

**Journal des erreurs.** Quand quelque chose échoue, l’application écrit une courte entrée dans un fichier d’erreurs sur notre serveur. L’entrée contient :

- l’heure et un numéro de référence aléatoire (celui affiché sur la page d’erreur) ;
- la méthode de la requête et l’adresse de la page sans ce qui suit un `?`, avec les noms d’utilisateur remplacés par `[user]` ;
- le statut de la réponse et la partie du code qui a échoué ;
- le message d’erreur technique, dont on a retiré les adresses e-mail, les adresses IP et tout ce qui ressemble à un mot de passe ou à une clé.

Les pages introuvables sont écrites dans un fichier séparé, chaque adresse au plus une fois par minute. Ces fichiers ne contiennent jamais votre adresse IP, les informations de votre navigateur, vos cookies, ce que vous avez saisi dans un formulaire, votre adresse e-mail ni votre nom d’utilisateur. Chaque fichier est limité à 5 Mo plus 5 copies plus anciennes ; à la limite, la plus ancienne est supprimée.

Les journaux de routage de notre hébergeur web contiennent les adresses IP des visiteurs. Ces journaux et les journaux JSON stdout de l’application sont conservés dans le flux de journaux du fournisseur pendant une durée maximale d’environ une semaine. Seul le titulaire du compte d’hébergement peut lire ce flux. Les journaux de l’application ne contiennent ni adresses IP ni données personnelles. Au lancement, nous n’utilisons ni archive de journaux à long terme ni module de journalisation, et notre fournisseur DNS ne sert pas de proxy pour le trafic du site. Nous mettons cette politique à jour avant d’ajouter une archive de journaux ou d’activer un proxy de trafic.

**Protection contre les abus.** Pour limiter les abus, nous comptons certaines actions (par exemple les mentions J’aime par heure) dans la base de données du site. Chaque compteur est un nombre lié à votre compte ou à un projet, sans adresse IP, valable 24 heures au plus. Ensuite il n’est plus utilisé, mais la ligne peut rester dans la base jusqu’à son nettoyage. Une exception : quand vous cherchez des personnes sans être connecté, le compteur est lié pendant 10 minutes à une empreinte salée à sens unique de votre adresse IP (jamais à l’adresse elle-même). Ce que vous recherchez n’est jamais conservé.

**Publicité et suivi.** Nous n’utilisons ni publicité ni scripts de suivi tiers. Les polices sont hébergées sur notre serveur.

**Sauvegardes.** Chaque jour, nous sauvegardons la base de données et les images envoyées (captures, photos de profil et couvertures) et gardons chaque sauvegarde 14 jours. Si vous supprimez votre compte, vos données restent dans ces sauvegardes jusqu’au remplacement de la dernière qui les contient, soit au plus 14 jours.
**Informations pour le recrutement.** Vous pouvez ajouter un statut professionnel, une spécialisation et des coordonnées à votre profil public. L’ajout d’un statut ou d’une spécialisation inscrit votre profil dans l’annuaire des créateurs. Vos coordonnées ne sont publiques que si vous les indiquez vous-même. Il peut s’agir d’une adresse e-mail ou d’un lien. Nous ne les importons jamais de votre compte GitHub.

**Historique des sceaux.** Nous conservons les dates de première attribution, de dernière confirmation et, le cas échéant, de perte de chaque sceau jusqu’à la suppression du projet ou du compte. L’onglet des preuves du profil public affiche les dates des sceaux en cours de validité pour les projets publiés. L’historique figure dans l’export de vos données.

**Statistiques pour le propriétaire.** Pour vous montrer à quelle fréquence votre profil et vos projets sont vus, nous comptons les vues de votre profil, les vues de chaque projet et les clics sur « Visiter le site » et « Contacter ». Nous ne conservons que des totaux hebdomadaires par profil ou projet (par exemple « 34 vues du profil en semaine 47 »), jamais qui a visité : ni adresse IP, ni informations du navigateur, ni cookie, ni identifiant de visiteur. Pour qu’une personne ne compte qu’une fois par jour, le site garde en cache jusqu’à la fin de la journée une empreinte salée à sens unique de l’adresse et du navigateur du visiteur (ou de l’id du compte s’il est connecté) ; le sel change chaque jour. Vos propres vues, l’équipe, les moteurs de recherche et autres robots ainsi que les aperçus de liens ne sont pas comptés. Vous seul voyez vos chiffres (Réglages → Statistiques). Les vues sont comptées par un petit script après l’affichage de la page ; sans JavaScript, seuls les clics sont comptés.

**E-mails de notre part.** Uniquement quand les notifications par e-mail sont activées sur le site, et uniquement selon vos choix dans Réglages → Notifications : état du projet (un domaine n’est plus vérifié, un site ne répond plus ou répond à nouveau, Steady obtenu ou perdu ; activé par défaut), nouveaux abonnés (au plus un e-mail par jour ; désactivé par défaut), un récapitulatif hebdomadaire de vos chiffres, de votre série, de vos poinçons et de ce qu’ont publié les personnes que vous suivez (désactivé par défaut) et les nouvelles de Shipmark (désactivé par défaut). Si vous indiquez une autre adresse, nous lui envoyons un lien de confirmation et ne l’utilisons qu’une fois celui-ci ouvert. Chaque e-mail contient un lien qui désactive ce type d’e-mail sans connexion. Les e-mails ne contiennent ni pixel de suivi ni lien de redirection : nous ne savons donc pas si vous les ouvrez. Nous conservons une trace de chaque e-mail (type, adresse, état, heure) et son texte pendant 90 jours pour l’envoyer et le renvoyer si besoin. Si notre service d’e-mail signale qu’une adresse est définitivement rejetée ou qu’un e-mail a été marqué comme spam, nous le notons et cessons d’y écrire. Les liens de confirmation expirent au bout de 3 jours et les liens de désabonnement au bout de 90 jours. Vos choix restent modifiables dans les réglages.


## Messages au support {#support}

Quand vous nous écrivez via le [formulaire de support](/support/), nous conservons le sujet, l’objet, votre message, l’adresse e-mail indiquée (ou celle de votre compte), le compte avec lequel vous étiez connecté, le numéro de référence d’une page d’erreur si vous en venez, et jusqu’à 3 pièces jointes. Les images sont réencodées comme les autres (les métadonnées cachées comme la position GPS sont supprimées) ; les fichiers texte sont conservés en texte. Les pièces jointes sont stockées dans un stockage privé sans adresse publique : seule l’équipe ayant accès à la boîte du support peut les télécharger. Nous utilisons votre adresse e-mail uniquement pour vous répondre.

Nous ne conservons ni votre adresse IP ni les informations de votre navigateur avec le message. Pour limiter le spam, le cache du serveur contient des compteurs identifiés par un hachage salé à sens unique de votre adresse IP, jamais par l’adresse elle-même. En production, ce cache utilise la base de données. Un compteur s’applique pendant 24 heures au maximum. Les lignes expirées du cache peuvent rester dans la base jusqu’à leur suppression lors de la maintenance quotidienne. Le hachage n’est conservé ni avec le message d’assistance ni dans les journaux de l’application.

Quand un message arrive, notre serveur envoie à la boîte de l’équipe un court avis en texte brut avec votre message et votre adresse e-mail, via notre fournisseur de messagerie (voir « Qui d’autre reçoit des données »). L’équipe peut ajouter des notes internes et indiquer un statut (nouveau, lu, répondu, clos). Nous lisons chaque message mais ne pouvons pas promettre de répondre à tous. Les messages clos sont supprimés 12 mois après leur envoi ; les autres restent jusqu’à leur clôture. « Télécharger mes données » contient les messages envoyés en étant connecté, et la suppression de votre compte les supprime, ainsi que ceux envoyés sans connexion depuis l’adresse e-mail de votre compte.

## Combien de temps nous les conservons {#retention}

- Votre compte, profil, projets, abonnements et mentions J’aime : jusqu’à ce que vous les supprimiez, ou que vous supprimiez votre compte.
- Messages au support et pièces jointes : clos, 12 mois après l’envoi ; les autres, jusqu’à leur clôture ; avec votre compte.
- Fils, réponses et images de la communauté : jusqu’à ce que vous les supprimiez ou supprimiez votre compte (ce qui reste est décrit plus haut, dans « Communauté »). Votes : jusqu’à ce que vous les retiriez ou supprimiez votre compte.
- Notifications de réponses : 90 jours.
- Photo de profil et couverture : jusqu’à ce que vous les retiriez ou remplaciez, ou supprimiez votre compte.
- Contrôles de disponibilité : 90 jours.
- Décisions de modération vous concernant (mises en sourdine, bannissements, projets retirés) et avis : tant que votre compte existe ; ils sont supprimés avec lui. Les signalements à votre sujet restent sans lien avec votre compte, avec seulement le nom affiché à l’époque.
- Empreinte de l’identifiant GitHub d’un compte banni : seulement jusqu’à la fin ou la levée du bannissement.
- Sessions de connexion : 2 semaines, ou jusqu’à la déconnexion.
- Signalements que vous avez faits : conservés après traitement. Si vous supprimez votre compte, ils restent sans votre nom.
- Journal d’audit : conservé. Les entrées concernant un compte supprimé ne contiennent ni le nom d’utilisateur ni l’e-mail.
- Compteurs de protection contre les abus : 24 heures au plus.
- Sauvegardes : 14 jours. Un compte supprimé en disparaît dans ce délai de 14 jours.
- Fichiers du journal des erreurs : jusqu’à ce qu’ils soient pleins (5 Mo plus 5 copies de 5 Mo), puis les entrées les plus anciennes sont supprimées.
- Journaux de routage de l’hébergement et stdout de l’application : jusqu’à environ une semaine dans le flux de journaux de l’hébergeur ; aucune archive à long terme au lancement.
- Statistiques pour le propriétaire : totaux hebdomadaires pendant 104 semaines ; l’empreinte qui compte une visite par jour, seulement jusqu’à la fin de cette journée.
- E-mails qui vous sont envoyés (type, adresse, état, texte) : 90 jours. La trace des récapitulatifs hebdomadaires envoyés : 1 an.

{{ billing_privacy }}

## Qui d’autre reçoit des données {#recipients}

- **Les prestataires d’hébergement web et de base de données gérée** exploitent l’application et conservent ses enregistrements pour nous.
- **Le stockage d’objets compatible S3** conserve les images téléversées et les pièces jointes privées d’assistance pour notre compte.
- **GitHub** assure la connexion et fournit les données de profil et de dépôts publics utilisées par nos vérifications. Sa propre politique de confidentialité s’applique à votre utilisation de GitHub.
- **Un prestataire d’envoi d’e-mails** distribue nos e-mails : les avis de support à notre équipe (avec le message et l’adresse de l’expéditeur) et, quand les notifications sont activées, les e-mails qui vous sont destinés (votre adresse et le contenu de l’e-mail). Il nous signale aussi quand une adresse est rejetée ou signale un spam.
- **Les serveurs DNS et web de votre projet** reçoivent nos requêtes de vérification. Ils voient l’adresse de notre serveur, pas celle du visiteur.

Nous ne vendons pas vos données et ne les partageons pas à des fins publicitaires.

## Vos droits {#rights}

- **Consulter et télécharger vos données :** Réglages → « Télécharger mes données » vous donne un fichier JSON avec votre profil (avec vos liens, compétences, projets épinglés et les adresses de votre photo et de votre couverture), vos informations GitHub, vos projets, votre journal de développement, vos mentions J’aime, vos abonnements, les signalements que vous avez faits, ainsi que les décisions de modération et avis vous concernant. Il contient aussi vos statistiques de propriétaire et vos réglages d’e-mail avec la liste des e-mails qui vous ont été envoyés.
- **Les corriger :** modifiez votre profil dans les Réglages et vos projets sur leurs pages.
- **Les supprimer :** Réglages → « Supprimer le compte ». Cela supprime aussitôt votre profil, votre photo et votre couverture et tous vos projets, mentions J’aime et abonnements, et c’est irréversible. Votre nom d’utilisateur redevient libre.
- **Communauté :** « Télécharger mes données » contient aussi vos fils, vos réponses, les adresses de vos images, vos votes et vos notifications de réponses. Supprimer votre compte supprime vos images de la communauté, vos votes, vos notifications et vos fils sans réponse d’autres personnes ; vos autres messages restent, sans votre nom, votre photo ni votre lien. Les images de la communauté sont dans les sauvegardes quotidiennes, comme les autres fichiers envoyés (14 jours).
- **Vous opposer ou réclamer :** écrivez à [{{ legal_contact_email }}](mailto:{{ legal_contact_email }}). Si vous vivez dans l’UE, au Royaume-Uni ou en Ukraine, vous pouvez aussi introduire une réclamation auprès de votre autorité de protection des données.

## Cookies {#cookies}

Nous n’utilisons que les cookies nécessaires au fonctionnement du site. Voir la [politique relative aux cookies](/legal/cookies/).

## Modifications {#changes}

Si cette politique change, nous mettons à jour la date en haut. Si le changement est important, nous vous demanderons d’accepter les Conditions mises à jour lors de votre prochaine visite.
