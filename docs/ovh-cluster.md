# Gaboma Hub sur le cluster

Ce guide s'enchaîne après le guide Wayizé (`docs/premier-cluster.md` du dépôt Wayizé). On le lit de haut en bas. Les numéros 1 à 9 sont ceux de Gaboma Hub. Ils ne reprennent pas les numéros du guide Wayizé.

Dans le terminal, on ne colle que le contenu d'un bloc de commandes (le cadre gris). Les titres, les phrases et les lignes « Ça a marché si » ne sont pas des commandes.

Wayizé publie un frontal et garde une API sur le réseau interne. Gaboma Hub n'a pas ce second processus : les pages, `/admin/` et le callback SingPay sont le même Django. La règle est la même. Seul le site a un Ingress. Redis n'en a pas.

Les manifests `deploy/k8s/*.json` décrivent une autre préparation, avec un Postgres à part. Ici, on utilise le Postgres déjà lancé pour Wayizé.

## Avant l'étape 1

Sur le VPS, une seule fois, le guide Wayizé a déjà fait :

- les étapes 1 à 7 (SSH, système, k3s, kubectl, Traefik, cert-manager, Let's Encrypt) ;
- l'étape 10.2 (le Postgres du namespace `donnees`).

Vérifiez, puis restez dans ce document :

```bash
kubectl get nodes
kubectl get clusterissuer letsencrypt
kubectl -n donnees get deploy postgres
```

Ça a marché si le nœud est `Ready`, l'émetteur `letsencrypt` est `True`, et le déploiement `postgres` existe. Sinon, terminez ces étapes dans le guide Wayizé, puis revenez ici à l'étape 1.

Les commandes se lancent sur le VPS. Si `whoami` affiche `root`, enlevez `sudo`.

| Processus | Rôle | Publié sur Internet |
| --- | --- | --- |
| `hub-web` | Le site. Gunicorn en local dans le pod, nginx sert `/media/` (logos, bannières). WhiteNoise sert `/static/`. | Oui, `hub.gabomazone.com` |
| `redis` | Cache et sessions | Non |

La base s'appelle `hub`. L'application lit `DATABASE_URL`. Le disque `hub-media` (2 Gio) est monté sur `/app/media`. L'utilisateur du conteneur est `hub`, uid 10001.

## 1. Namespace

```bash
kubectl create namespace hub
kubectl get namespaces
```

Ça a marché si `hub` apparaît.

## 2. Nom de domaine

Même IPv4 que Wayizé. Dans la zone `gabomazone.com`, une entrée `A` pour `hub`, pas un `CNAME` en plus. Si cette entrée existe déjà et pointe ailleurs, changez sa cible vers l'IPv4 du VPS.

```bash
dig +short hub.gabomazone.com
dig +short wayize.gabomazone.com
```

Ça a marché si les deux commandes affichent la même adresse.

## 3. Base de données

```bash
APP_PW=$(python3 -c "import secrets; print(secrets.token_urlsafe(24))")
kubectl -n donnees exec -i deploy/postgres -- psql -U postgres -v ON_ERROR_STOP=1 <<SQL
CREATE USER hub WITH PASSWORD '${APP_PW}';
CREATE DATABASE hub OWNER hub;
SQL
```

Gardez `APP_PW` jusqu'à l'étape 5. Si l'utilisateur existe déjà, ne relancez pas le `CREATE`.

Ça a marché si `psql` répond deux fois `CREATE`.

## 4. Image

Faites le choix A ou le choix B, pas les deux. Notez la lettre : elle revient aux étapes 6 et 9.

Le dépôt doit contenir `deploy/k8s/cluster/` et le `Dockerfile`. Poussez-les sur `main` avant de cloner. Le workflow `ci.yml` déjà présent publie une étiquette `v*` après les tests. Le choix A publie en plus l'étiquette `main`, celle du cluster.

### Choix A — GitHub Actions

```bash
sudo mkdir -p /srv/hub
sudo chown "$USER:$USER" /srv/hub
git clone https://github.com/Stevy64/Gaboma-Hub.git /srv/hub
cd /srv/hub
mkdir -p .github/workflows
cp deploy/hub-image.yml .github/workflows/hub-image.yml
git add .github/workflows/hub-image.yml
git commit -m "Build the Gaboma Hub image on GHCR."
git push origin main
```

Si `git push` demande un mot de passe, c'est un jeton GitHub. Ne l'écrivez pas dans le dépôt.

L'onglet Actions doit devenir vert. L'image s'appelle `ghcr.io/stevy64/gaboma-hub`, étiquette `main`. Rendez le paquet public, puis :

```bash
sudo k3s ctr images pull ghcr.io/stevy64/gaboma-hub:main
```

Ça a marché si la commande se termine sans `unauthorized`.

Si le paquet reste privé :

```bash
read -rs GHCR_TOKEN
kubectl -n hub create secret docker-registry ghcr \
  --docker-server=ghcr.io \
  --docker-username=Stevy64 \
  --docker-password="$GHCR_TOKEN"
unset GHCR_TOKEN
```

Ajoutez `imagePullSecrets: [{name: ghcr}]` sous `spec.template.spec` du Deployment et du Job. Passez à l'étape 5.

### Choix B — Construire sur le VPS

```bash
sudo apt install -y docker.io
sudo mkdir -p /srv/hub
sudo chown "$USER:$USER" /srv/hub
if [ ! -d /srv/hub/.git ]; then
  git clone https://github.com/Stevy64/Gaboma-Hub.git /srv/hub
fi
cd /srv/hub
git pull --ff-only
sudo docker build -t gaboma-hub:1 .
sudo docker save gaboma-hub:1 | sudo k3s ctr images import -
sudo k3s ctr images ls | grep gaboma-hub
```

Ça a marché si `grep` affiche `docker.io/library/gaboma-hub:1`.

Passez à l'étape 5. À l'étape 6, la commande sera `hub-deploy local`.

## 5. Variables

`DEBUG=false` sans `SECRET_KEY` empêche le démarrage. `SECURE_SSL_REDIRECT=true` marque les cookies comme sûrs. Les sondes `/health/live/` et `/health/ready/` ne sont pas redirigées. `TRUST_PROXY_HEADERS=true` fait lire `X-Forwarded-Proto`. `/health/ready/` interroge la base et Redis.

```bash
WEB_KEY=$(python3 -c "import secrets; print(secrets.token_urlsafe(48))")
sudo mkdir -p /etc/hub
sudo tee /etc/hub/app.env >/dev/null <<EOF
DEBUG=false
SECRET_KEY=${WEB_KEY}
ALLOWED_HOSTS=hub.gabomazone.com,localhost,127.0.0.1
CSRF_TRUSTED_ORIGINS=https://hub.gabomazone.com
PUBLIC_BASE_URL=https://hub.gabomazone.com
TRUST_PROXY_HEADERS=true
SECURE_SSL_REDIRECT=true
DATABASE_URL=postgresql://hub:${APP_PW}@postgres.donnees.svc.cluster.local:5432/hub?sslmode=disable
REDIS_URL=redis://redis:6379/0
EOF
sudo chmod 600 /etc/hub/app.env
unset WEB_KEY APP_PW
sudo k3s kubectl -n hub create secret generic hub --from-env-file=/etc/hub/app.env
```

Ça a marché si `kubectl -n hub get secrets` liste `hub`.

`PUBLIC_BASE_URL` est le domaine canonique : balises Open Graph, `robots.txt` et `/sitemap.xml`. La migration `django.contrib.sites` (faite avec `manage.py migrate`) enregistre ce domaine. Après le déploiement, `curl -fsS https://hub.gabomazone.com/robots.txt` doit autoriser `/` et citer le sitemap, et `curl -fsS https://hub.gabomazone.com/sitemap.xml` ne doit lister que l'accueil, la FAQ, les conditions et les fiches publiées. Tant que `DEBUG=true`, `robots.txt` répond `Disallow: /`.

Le site s'ouvre sans SingPay. Avant d'encaisser, ajoutez les clés de production dans `/etc/hub/app.env` (les noms sont dans `deploy/cluster.env.example`), supprimez le Secret, recréez-le, puis refaites l'étape 9. Le callback à déclarer est `https://hub.gabomazone.com/paiements/singpay/callback/`.

L'e-mail se pose de la même façon. Sans `EMAIL_HOST`, Django écrit le message dans les journaux du pod.

## 6. Lancer

```bash
sudo install -m 755 /srv/hub/deploy/k8s/cluster/update.sh /usr/local/bin/hub-deploy
```

Si vous avez choisi A à l'étape 4 :

```bash
hub-deploy
```

Si vous avez choisi B à l'étape 4 :

```bash
hub-deploy local
```

Le script attend Redis, joue la migration, puis lance le site. Si la migration échoue, il s'arrête.

```bash
kubectl -n hub logs job/hub-migrate
```

Ça a marché si la commande se termine sans erreur.

## 7. Vérifier

```bash
kubectl -n hub get certificate
curl -fsS https://hub.gabomazone.com/health/ready/
```

Ça a marché si `hub-tls` est `READY` = `True` et si `curl` affiche `"status": "ok"`.

S'il reste `False` : `kubectl -n hub describe certificate hub-tls`.

## 8. Compte administrateur

Aucun compte de démonstration n'est créé.

```bash
kubectl -n hub exec -it deploy/hub-web -c gunicorn -- python manage.py createsuperuser
```

Le catalogue de référence, si vous le voulez :

```bash
kubectl -n hub exec deploy/hub-web -c gunicorn -- python manage.py seed_hub
```

Ouvrez `https://hub.gabomazone.com/` puis `https://hub.gabomazone.com/admin/`.

```bash
kubectl -n hub logs deploy/hub-web -c gunicorn
```

## 9. Mettre à jour

On refait seulement cette étape à chaque publication, sur le VPS. Les étapes 1 à 8 ne se rejouent pas. Le Secret `hub`, la base `hub` et le disque `hub-media` restent en place. On ne recrée pas l'utilisateur Postgres et on ne supprime pas le namespace.

La lettre notée à l'étape 4 ne change pas d'une publication à l'autre. Choix A : l'image vient de GitHub (`ghcr.io/stevy64/gaboma-hub:main`). Choix B : elle est construite sur le VPS (`gaboma-hub:1`).

Cette publication ajoute la console sur `/admin/`, les migrations `hub` jusqu'à `0028`, le sitemap et `robots.txt`. `manage.py migrate` joue aussi `django.contrib.sites` et enregistre le domaine pris dans `PUBLIC_BASE_URL`. Ce domaine doit rester `https://hub.gabomazone.com`, et `DEBUG` doit rester `false`. Sinon Google voit `Disallow: /`, ou les liens canoniques pointent vers une mauvaise adresse.

### 9.1 Récupérer le code

```bash
cd /srv/hub
git pull --ff-only
sudo install -m 755 /srv/hub/deploy/k8s/cluster/update.sh /usr/local/bin/hub-deploy
```

Ça a marché si git affiche `Already up to date` ou `Fast-forward`. S'il affiche `Not possible to fast-forward`, ne forcez rien : le dossier `/srv/hub` a été modifié à la main. La seconde commande réinstalle `hub-deploy` : le script du dépôt est celui qui migre avant de redémarrer.

### 9.2 Image

#### Choix A

Le push sur `main` lance le workflow `image` s'il est installé dans `.github/workflows/hub-image.yml`. Attendez que l'onglet Actions soit vert. L'étiquette `main` de `ghcr.io/stevy64/gaboma-hub` est alors prête. Rien ne se construit sur le VPS.

```bash
sudo k3s ctr images pull ghcr.io/stevy64/gaboma-hub:main
```

Ça a marché si la commande se termine sans `unauthorized`.

#### Choix B

```bash
cd /srv/hub
sudo docker build -t gaboma-hub:1 .
sudo docker save gaboma-hub:1 | sudo k3s ctr images import -
sudo k3s ctr images ls | grep gaboma-hub
```

Ça a marché si `grep` affiche `docker.io/library/gaboma-hub:1`.

### 9.3 Appliquer

Le script attend Redis, supprime l'ancien Job, joue `manage.py migrate --noinput`, puis redémarre `hub-web`. Si la migration échoue, il s'arrête et le site déjà en service reste. Les fichiers de `/app/media` ne sont pas touchés.

Choix A :

```bash
hub-deploy
```

Choix B :

```bash
hub-deploy local
```

Si la commande s'arrête sur le Job :

```bash
kubectl -n hub logs job/hub-migrate
```

Corrigez la cause, puis relancez la même commande `hub-deploy`. Ne supprimez pas le disque `hub-media` pour recommencer.

Ça a marché si la commande se termine sans erreur et si les journaux du Job se terminent par les migrations `hub` et `sites`, sans traceback.

### 9.4 Vérifier

```bash
kubectl -n hub rollout status deployment/hub-web
curl -fsS https://hub.gabomazone.com/health/ready/
curl -fsS https://hub.gabomazone.com/robots.txt
curl -fsS https://hub.gabomazone.com/sitemap.xml
```

Ça a marché si :

- le rollout affiche `successfully rolled out` ;
- la sonde affiche `"status": "ok"` ;
- `robots.txt` contient `Allow: /`, `Disallow: /admin/` et `Sitemap: https://hub.gabomazone.com/sitemap.xml` ;
- `sitemap.xml` cite l'accueil, la FAQ, les conditions et des fiches déjà publiées, pas `/admin/` ni `/compte/`.

Ouvrez ensuite :

- `https://hub.gabomazone.com/`
- `https://hub.gabomazone.com/admin/` pour la console
- `https://hub.gabomazone.com/admin/systeme/` seulement si vous avez besoin de l'admin Django

```bash
kubectl -n hub logs deploy/hub-web -c gunicorn --tail=80
```

### 9.5 Revenir à la version d'avant

Le SHA est celui du job Actions précédent. Ceci remet le site sur cette image. Cela ne défait pas une migration déjà jouée : si le schéma a changé, restaurez la sauvegarde de la base pendant une fenêtre de maintenance.

```bash
kubectl -n hub set image deployment/hub-web gunicorn=ghcr.io/stevy64/gaboma-hub:SHA
kubectl -n hub rollout status deployment/hub-web
```

Le prochain `hub-deploy` reprend l'étiquette `main`, parce que les manifests disent `:main`. Pour rester sur l'ancienne version, ne relancez pas `hub-deploy` tant que `main` n'est pas revenu au bon commit.

## À ne pas faire

- Refaire les étapes 1 à 7 du guide Wayizé, ni installer un second Postgres.
- Publier 8000 ou 6379.
- Activer `ufw`.
- Commiter `/etc/hub/app.env`, ou réutiliser le Secret `wayize`.
- Lancer `hub-deploy` sans `local` si l'image a été construite sur le VPS.
- Passer `DEBUG=true` sur le cluster pour « tester » : `robots.txt` interdit alors tout le site.
- Changer `PUBLIC_BASE_URL` vers `localhost` ou une IP : le sitemap et les liens canoniques suivraient cette adresse.
- Relancer `CREATE USER` si la base existe déjà.
- Supprimer le disque `hub-media` pour mettre à jour : les logos et les bannières y sont.
