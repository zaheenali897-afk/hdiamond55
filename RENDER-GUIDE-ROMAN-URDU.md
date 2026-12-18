# Render par website live karna — step by step (Roman Urdu, beginners ke liye)

Is guide ke baad:
- Saara data **Neon PostgreSQL** mein hoga (SQLite online kabhi nahi — site start hi nahi hogi). Har
  redeploy/restart ke baad bhi data rahega, kyunke database Render se bahar Neon par hai.
- Purane users (unke passwords ke saath), products, variations, orders, reviews, settings, pages aur saari photos
  **pehle hi deploy** mein live site par aa jayengi.
- Commands **Windows PowerShell** ke liye hain. `#` wali lines comment hain, unhein type na karein.
- `<...>` wali jagah apni value likhein.

---

## Step 0 — Pehle backup (zaroori)

1. Apna purana `db.sqlite3` aur purana `media` folder **copy** karein, kisi alag jagah, jaise
   `D:\hdiamond-backup-2026-12-17\`. Original files ko kabhi delete ya overwrite na karein.
2. Saare kaam neeche **copy** par hote hain. Purana folder sirf parha jata hai.

## Step 1 — Naya version apne computer par chalayein

1. Is ZIP ko ek **naye** folder mein unzip karein, jaise `E:\hdiamond-v10`.
2. Us folder mein PowerShell kholein (folder mein `Shift + Right click` › *Open PowerShell window here*):
   ```powershell
   py -3.12 -m venv .venv
   .venv\Scripts\activate
   pip install -r requirements.txt
   ```

## Step 2 — Purane data ki copy ko naye version tak upgrade karein

1. Purana data is naye folder mein laayein (purana folder sirf parha jayega, badla nahi jayega):
   ```powershell
   python manage.py bring_old_data "<PURANE PROJECT FOLDER KA PATH>"
   ```
   Ye `db.sqlite3` aur `media` copy karta hai, phir `migrate` chalata hai.
   *Agar "Conflicting migrations" ka error aaye:* naya folder khali rakh kar ye chalayein:
   `python manage.py import_old_database "<PURANE db.sqlite3 KA PATH>"` aur photos ka `media` folder haath se copy karein.
2. Record ginti save karein aur data export banayein:
   ```powershell
   python manage.py count_records > counts-old.txt
   python manage.py backup_data
   ```
   Ye `backups\<tareekh_waqt>\data.json` banata hai. Ye file **customer data** hai: Git ya email mein mat daalein.
3. Site ek dafa local chala kar dekh lein: `python manage.py runserver` › http://127.0.0.1:8000

## Step 3 — Cloudflare R2 bucket (photos + data export ke liye)

1. https://dash.cloudflare.com › **R2 Object Storage** (pehli dafa R2 "purchase"/enable karna parta hai; 10 GB tak free).
2. **Create bucket** › naam `hdiamond-media` › Create. Bucket **private** rehne dein (public access ON na karein).
3. R2 › **Manage R2 API Tokens** › **Create API token** › permission **Object Read & Write** › *Apply to specific
   bucket* › `hdiamond-media` › Create.
4. Ye 4 values kahin safe likh lein (secret sirf ek dafa dikhta hai):

| Naam | Value |
|---|---|
| `AWS_ACCESS_KEY_ID` | Access Key ID |
| `AWS_SECRET_ACCESS_KEY` | Secret Access Key |
| `AWS_S3_ENDPOINT_URL` | `https://<ACCOUNT_ID>.r2.cloudflarestorage.com` |
| `AWS_STORAGE_BUCKET_NAME` | `hdiamond-media` |

## Step 3B — Neon database tayyar karein

1. https://console.neon.tech › apna project kholein (region **AWS Europe Central 1 (Frankfurt)** behtar hai, Render
   bhi Frankfurt mein hai). Naya project bana rahe hain to Postgres 16 ya 17 chunein.
2. **Pehle deploy ke liye database KHALI hona chahiye** (koi users/products/orders nahi). Do soorat:
   - Neon mein abhi koi asal data nahi (ya sirf purani testing): naya khali database banayein —
     **Databases › New database** › naam `hdiamond`. Purane database ko delete na karein.
   - Neon mein pehle se aapki **asli live site ka data** hai: phir wahi database aapka data hai. Is surat mein
     Render par `SEED_IMPORT=off` daalein, import ki zaroorat nahi. (Shak ho to pehle mujh se poochh lein.)
3. **Connect** button › database `hdiamond` chunein › connection string copy karein. Aisi hogi:
   `postgresql://neondb_owner:<password>@ep-xxxx-pooler.eu-central-1.aws.neon.tech/hdiamond?sslmode=require&channel_binding=require`
   Pooled (`-pooler`) ho ya na ho, dono chalengi: site migrations aur import ke liye khud direct connection use karti hai.
4. Ye string **password** hai: sirf Render mein paste karein, Git/WhatsApp/email mein nahi.

## Step 4 — Photos bucket mein upload karein aur check karein

Usi PowerShell mein (Step 2 wala folder, `.venv` active). **`DATABASE_URL` set NA karein** — photos ki list aapke
upgraded local database se aati hai:
```powershell
$env:MEDIA_STORAGE="s3"
$env:AWS_STORAGE_BUCKET_NAME="hdiamond-media"
$env:AWS_ACCESS_KEY_ID="<Access Key ID>"
$env:AWS_SECRET_ACCESS_KEY="<Secret Access Key>"
$env:AWS_S3_ENDPOINT_URL="https://<ACCOUNT_ID>.r2.cloudflarestorage.com"
$env:AWS_S3_REGION_NAME="auto"

python manage.py upload_media_to_storage --dry-run     # sirf dikhata hai kya copy hoga
python manage.py upload_media_to_storage               # copy karta hai (kuch delete/overwrite nahi karta)
python manage.py upload_media_to_storage --verify      # hona chahiye: "All N picture(s) ... are in storage."
```
Agar `--verify` koi photo "missing" bataye: wo photo aapke purane `media` folder mein bhi nahi thi. Usay dhoond kar
`media` mein rakhein aur dobara upload chalayein (warna deploy ruk jayega — ye jaan boojh kar hai).

## Step 5 — Data export ko bucket ki PRIVATE jagah par rakhein

```powershell
python manage.py import_seed_once --upload backups\<tareekh_waqt>\data.json
```
Ye file bucket mein `private/seed/data.json` par jati hai — `media/` (photos wala hissa) se **bahar**.
Agar wahan pehle se file ho to ye usay replace nahi karta.
Phir PowerShell **band** kar dein (taake ye keys terminal mein na rahein).

## Step 6 — Code GitHub par daalein

```powershell
git init
git add .
git status
```
`git status` ki list mein **ye nahi hone chahiye**: `.env`, `db.sqlite3`, `media/`, `backups/`, `data.json`,
`counts-old.txt`. (`.gitignore` inhein rokta hai.) Phir:
```powershell
git commit -m "H Diamond V10"
git branch -M main
git remote add origin https://github.com/<APKA-GITHUB-NAAM>/hdiamond-website.git
git push -u origin main
```
(GitHub par pehle ek **private** khali repository banayein.)

## Step 7 — Render par Blueprint se deploy

1. https://dashboard.render.com › **New** › **Blueprint** › GitHub connect › repository chunein › **Apply**.
2. Render ye 5 values poochega: `DATABASE_URL` = Step 3B wali **Neon connection string**, aur Step 3 wali
   `AWS_STORAGE_BUCKET_NAME`, `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `AWS_S3_ENDPOINT_URL`.
   Render ab apna database **nahi** banata. Baqi sab `render.yaml` mein pehle se hai: `DJANGO_SECRET_KEY`
   (Render khud random banata hai), `DJANGO_DEBUG=False`, `MEDIA_STORAGE=s3`,
   `DJANGO_ALLOWED_HOSTS=hdiamondjewellery.co.uk,www.hdiamondjewellery.co.uk`.
   *Domain alag hai?* to deploy se pehle `render.yaml` mein `DJANGO_ALLOWED_HOSTS` badal kar push karein.
3. Web service ka plan **`starter` (paid)** hai: free plan mein pre-deploy step nahi hota aur site so jati hai.
   Database ka kharcha Neon par hota hai (Render par nahi).
4. Deploy log mein ye dikhna chahiye (**Events › Deploy › Logs**):
   ```
   Migrations applied.
   Live database is empty. Importing seed from bucket hdiamond-media/private/seed/data.json ...
   All N photo(s) used by the data are in the bucket.
   Imported N rows from the seed.
   Live database now has X users, Y products, Z orders.
   ```
   Agar import fail ho: deploy ruk jata hai, database waisa hi rehta hai, aur log mein saaf wajah likhi hoti hai.
   Wajah theek karein aur **Manual Deploy › Deploy latest commit** dabayein.

## Step 8 — Live site check karein

1. `https://<service>.onrender.com/readyz/` → `{"status": "ok", "database": "ok", ...}`
2. Home, Shop, ek product (photos dikhein), Bag, Checkout kholein.
3. Apne **purane** admin email aur password se login karein › Dashboard › products/orders dekhein.
4. Ginti milayein (Neon connection string use karein):
   ```powershell
   $env:DATABASE_URL="<Neon connection string>"
   python manage.py count_records > counts-live.txt
   Compare-Object (Get-Content counts-old.txt) (Get-Content counts-live.txt)
   Remove-Item Env:DATABASE_URL
   ```
   Kuch print na ho = sab barabar. Agar aap site/dashboard pehle khol chuke hain to ye 3 cheezein extra aa sakti hain
   (site khud banati hai, ye normal hai): `website.SystemPage`, `website.CustomStyle`, `dashboard.DashboardTheme`.

## Step 9 — Kamyab import ke baad data export bucket se delete karein

Tareeqa A (command — mehfooz: agar live database khali ho to delete karne se inkaar kar deta hai):
```powershell
$env:DATABASE_URL="<Neon connection string>"
$env:MEDIA_STORAGE="s3"
$env:AWS_STORAGE_BUCKET_NAME="hdiamond-media"
$env:AWS_ACCESS_KEY_ID="<Access Key ID>"
$env:AWS_SECRET_ACCESS_KEY="<Secret Access Key>"
$env:AWS_S3_ENDPOINT_URL="https://<ACCOUNT_ID>.r2.cloudflarestorage.com"
$env:AWS_S3_REGION_NAME="auto"
python manage.py import_seed_once --delete-seed
```
Phir PowerShell band kar dein.

Tareeqa B (dashboard): Cloudflare › R2 › `hdiamond-media` › folder `private` › `seed` › `data.json` ke saath
**⋯** › **Delete**. Sirf yehi file — `media` folder ko haath na lagayein.

Delete ke baad agle saare deploys log mein likhenge "Seed import not needed; nothing changed."
Apne computer wala `backups\...` folder kisi safe, offline jagah rakh lein (usmein customer data hai).

## Step 10 — Domain lagayein

Render › web service › **Settings › Custom Domains** › `hdiamondjewellery.co.uk` aur `www.hdiamondjewellery.co.uk`
dono add karein › jo DNS records Render dikhaye, wo domain registrar par banayein. HTTPS khud lag jata hai.

## Step 11 — Aakhir mein

- Dashboard › Password se admin password **badal** dein.
- Neon › project › **Restore / Backup & Restore** mein restore window dekh lein. Free plan ki window bohat chhoti
  hoti hai; asli dukaan ke liye paid Neon plan (lambi restore history) behtar hai. Mahine mein ek dafa
  `python manage.py backup_data` (DATABASE_URL = Neon) chala kar apne computer par bhi copy rakhein.
- Footer mein "Ring size guide" ka link `/journal/ring-size-guide/` par jata hai. Agar Journal mein us slug ki post
  nahi hai to wo page 404 deta hai: Dashboard › Journal mein `ring-size-guide` slug ki post banayein, ya
  Dashboard › Menus mein link badal dein.

## Masle aur hal

| Nazar aaye | Wajah / hal |
|---|---|
| Deploy log: `seed file was not found in bucket` | Step 5 dobara karein (file `private/seed/data.json` par honi chahiye). |
| Deploy log: `N photo(s) ... missing from the bucket` | Step 4 dobara (`--verify` tak). |
| Deploy log: `Cannot connect to the database` | Render › Environment › `DATABASE_URL` mein Neon string dobara paste karein (poori, `?sslmode=require` ke saath). Neon project suspended/deleted to nahi? |
| Deploy log: `Live database already has data` (pehle deploy par) | Neon database khali nahi tha. Step 3B dekhein. |
| Deploy log: `MEDIA_STORAGE=s3 needs ...` | Render › Environment mein 4 bucket values check karein. |
| Browser: "Bad Request (400)" | Domain `DJANGO_ALLOWED_HOSTS` mein nahi. Render › Environment mein add karein. |
| "403 CSRF" | Site `https://` aur sahi domain se kholein. |
| Login nahi hota | Wahi email/username aur purana password; zaroorat ho to "Forgot password". |
| Khali site chahiye (data import nahi) | Render › Environment mein `SEED_IMPORT=off`. |
