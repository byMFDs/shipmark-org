# Comment fonctionne la preuve

Un projet peut obtenir trois poinçons. Chacun est un fait que nous contrôlons nous-mêmes et contrôlons à nouveau, jamais quelque chose que l’auteur saisit.

Les poinçons sont calculés à partir des derniers contrôles à chaque affichage d’une page : un poinçon qui n’est plus justifié disparaît tout simplement. Aucun ne dit qui a écrit le code.

## Repo owner {#authored}

**Ce que cela signifie :** le dépôt GitHub public lié au projet appartient au compte GitHub personnel de la personne qui l’a publié, ou contient le fichier de vérification de ce projet, que seule une personne ayant un accès en écriture peut ajouter. Il porte sur le dépôt, pas sur qui a écrit le code.

**Comment l’obtenir :**

1. Sur la page de modification du projet, indiquez le dépôt sous la forme `owner/name` et enregistrez.
2. Cliquez sur « Contrôler le dépôt ». Nous interrogeons l’API publique de GitHub.
3. Si le dépôt appartient à votre compte GitHub personnel et n’est pas un fork, le poinçon apparaît.
4. Dépôt d’une organisation ou d’une équipe : copiez le jeton du projet dans « Dépôt d’une organisation ou d’une équipe ? », ajoutez à la racine de la branche par défaut un fichier `.shipmark-verify` contenant uniquement ce jeton, puis cliquez de nouveau sur « Contrôler le dépôt ».

Nous comparons comptes et dépôts par leurs identifiants numériques GitHub, pas par leurs noms : un renommage ne change rien, et un dépôt supprimé puis recréé sous le même nom est un autre dépôt. Nous ne lisons que des données publiques.

**Ce que nous enregistrons aussi :** la date de création du dépôt, son premier commit, combien de commits viennent de votre compte et quand ont eu lieu le premier et le dernier, et pendant combien de semaines vos commits ont modifié du code (les robots ne comptent pas). La page du projet présente ces faits sous « Ce qui a été contrôlé ». Les dates des commits sont écrites par la personne qui fait le commit : elles décrivent l’historique, elles ne le prouvent pas.

**Comment il est contrôlé à nouveau :** chaque semaine, nous retrouvons le dépôt par son identifiant.

## Domain verified {#live}

**Ce que cela signifie :** l’auteur contrôle le domaine sur lequel tourne le projet.

**Comment l’obtenir :**

1. Ajoutez l’adresse du site sur la page de modification du projet et enregistrez. La page affiche alors un jeton créé pour ce projet et ce domaine.
2. Publiez le jeton de l’une de ces deux façons :
   - un enregistrement TXT dans le DNS du domaine (fonctionne pour tout site), ou
   - une balise meta dans le `<head>` de la page d’accueil, qui doit s’ouvrir publiquement (sans connexion), répondre 200 OK en moins de 5 secondes et peser moins de 512 Ko.
3. Cliquez sur « Vérifier maintenant ». Les changements DNS peuvent apparaître après quelques minutes, parfois après une heure.
4. Gardez ensuite l’enregistrement ou la balise : ils sont contrôlés à nouveau.

`www.example.com` et `example.com` comptent comme le même domaine. L’adresse de base d’un service d’hébergement partagé par de nombreux sites (comme `github.io` ou `vercel.app`) ne peut pas être vérifiée ; votre propre adresse sur ce service (`yourname.github.io`), si.

**Comment il est contrôlé à nouveau :** une fois par jour, nous contrôlons chaque domaine qui n’a pas été confirmé au cours des 30 derniers jours. Le poinçon ne vaut que si le domaine a été confirmé au cours des 35 derniers jours.

## Steady {#steady}

**Ce que cela signifie :** le projet reste en ligne, pas seulement le jour du lancement.

**Comment l’obtenir :** il n’y a rien à faire. Tant qu’un projet a Domain verified, nous interrogeons son adresse environ toutes les 3 heures. Un contrôle réussit quand le site répond avec un statut HTTP inférieur à 400 en moins de 5 secondes, depuis le domaine vérifié (une réponse obtenue seulement après une redirection vers un autre domaine ne compte pas). Le poinçon est obtenu quand, sur les 30 derniers jours :

- il y a eu au moins 40 contrôles, et
- au moins 95 % d’entre eux ont réussi.

La page du projet affiche le pourcentage de disponibilité et une bande de 30 jours. Les résultats sont conservés 90 jours.

## Quand un contrôle échoue {#when-checks-fail}

Un poinçon disparaît dès que son fait n’est plus vrai, et revient quand le contrôle réussit de nouveau. Chaque obtention et chaque retrait de Repo owner ou de Domain verified sont inscrits dans notre journal interne.

- **Repo owner** est retiré si le dépôt est supprimé, rendu privé ou transféré à un autre compte, devient un fork, si le fichier de vérification a disparu ou si l’auteur lie un autre dépôt. Si GitHub ne répond pas, rien ne change et le passage suivant réessaie.
- **Domain verified** est retiré immédiatement si le jeton a disparu du DNS ou de la page d’accueil. Si le site ou son DNS ne répond pas, nous réessayons au passage suivant ; après 35 jours sans confirmation, le poinçon disparaît. Changer l’adresse du projet pour un autre domaine fait tout recommencer.
- **Steady** est retiré quand la disponibilité des 30 derniers jours passe sous 95 % ou quand le projet perd Domain verified. Une courte panne ne le retire pas.

Un « Vérifier maintenant » manuel qui échoue ne retire jamais un poinçon : vous essayez peut-être simplement l’autre méthode.

## Comment nous empêchons la triche {#anti-gaming}

- Un domaine ne peut être vérifié que pour un seul projet à la fois, et un dépôt ne peut être lié qu’à un seul projet.
- Les jetons sont aléatoires, créés pour un projet et un domaine, et jamais réutilisés.
- Les forks ne comptent jamais, sur aucun chemin vers Repo owner.
- Repo owner attend une courte vérification manuelle dans trois cas : le premier commit est bien plus ancien que le dépôt, le même premier commit appartient à un dépôt lié à un autre projet ici, ou GitHub n’affiche aucun commit de votre compte.
- Les contrôles sont limités : jusqu’à 5 contrôles de domaine par tranche de 10 minutes, et le même dépôt une fois toutes les 10 minutes.
- Chacun peut signaler un projet qu’il pense copié ou trompeur. Les modérateurs examinent les signalements et peuvent masquer des projets.

## Ce qui est déclaré par l’auteur {#self-declared}

Ces éléments d’un projet sont rédigés par l’auteur et ne sont **pas** contrôlés par nous. La page les signale comme « déclaré par l’auteur » :

- « Créé avec » : les outils d’IA que l’auteur dit avoir utilisés ;
- le temps de développement et l’histoire de sa création ;
- nom, accroche, description, captures d’écran, étiquettes et date de lancement.

## Ce que nous ne pouvons pas contrôler {#limits}

{{ site_name }} contrôle des faits qu’il peut prouver : à qui appartient le dépôt GitHub lié, qui contrôle le domaine et si le site répond. Il ne contrôle pas et ne peut pas contrôler qui a écrit le code, quelle part d’IA a été utilisée, ni la qualité ou la sécurité d’un produit. Le propriétaire du dépôt peut modifier l’historique et les dates des commits. Si vous pensez qu’un projet est copié, signalez-le.

## Badges à côté d’un nom {#badges}

Les badges décrivent le rôle d’une personne sur {{ site_name }}, pas ses projets. Ils sont attribués par les administrateurs du site et indiquent quand ils l’ont été.

- **Compte officiel :** géré par l’équipe {{ site_name }}, par exemple le compte qui publie les actualités. Il n’a aucun droit particulier sur le site.
- **Modérateur :** une personne qui aide à modérer {{ site_name }}. Les modérateurs examinent les signalements et peuvent retirer du contenu ou limiter des comptes dans des limites fixes, toujours avec un motif que la personne voit.

Touchez ou cliquez sur un badge pour voir ce qu’il signifie et depuis quand la personne l’a. Les badges ne s’achètent pas et ne se demandent pas.
