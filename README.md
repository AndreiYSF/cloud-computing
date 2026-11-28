# TaskFlow: gestionar de task-uri pe Azure

Proiect pentru cursul de Cloud Computing (FMI). O aplicație web de gestionare a proiectelor și task-urilor în echipă. Are autentificare și autorizare pe roluri, o bază de date privată (inaccesibilă din internet), atașamente în Blob Storage, notificări prin email trimise asincron printr-o coadă de mesaje și infrastructură descrisă complet ca cod, creată și ștearsă din scripturi.

---

## 1. Cerințe și cum sunt acoperite

| Cerință curs | Acoperire |
|---|---|
| Cel puțin o resursă compute | **Azure App Service** (API + frontend), **Azure Functions** (worker notificări) |
| Bază de date / object storage | **Azure SQL Database** + **Blob Storage** (atașamente) |
| Aplicație securizată, DB neexpusă în internet | SQL cu acces public dezactivat, accesibil doar prin **Private Endpoint** din VNet. Conectare cu **Managed Identity** (Entra ID), fără parole. Secretele stau în **Key Vault**. Verificabil cu `scripts/check-private-sql.sh`. |
| Autentificare | Cont cu email + parolă (hash **bcrypt**), token **JWT** semnat cu o cheie din Key Vault, rate limiting la login |
| Autorizare | Roluri `Admin` / `Member` + reguli la nivel de resursă (doar membrii unui proiect îi văd task-urile) |
| Coadă de mesaje | **Azure Service Bus** (queue). API-ul publică evenimente, iar Function-ul le consumă și trimite email prin **Azure Communication Services** |
| Deployment scriptat | **Bicep** (10 module) + `az cli`: `scripts/deploy.sh` / `scripts/teardown.sh` |
| Nu „Hello World” | CRUD proiecte, membri, task-uri, comentarii, atașamente, statusuri, filtrare, roluri, notificări și remindere programate |

---

## 2. Funcționalități

**Utilizator `Member`**
- Își creează cont și se loghează
- Vede doar proiectele în care este membru
- Vede și filtrează task-urile (status, prioritate, assignee) și schimbă statusul task-urilor asignate lui
- Adaugă comentarii și atașamente (și își șterge propriile atașamente)
- Primește email când i se asignează un task și cu 24h înainte de deadline

**Utilizator `Admin`** (toate drepturile `Member`, plus)
- Creează, editează și șterge proiecte
- Adaugă sau scoate membri din proiecte
- Creează, editează, asignează și șterge task-uri
- Vede toate proiectele
- Schimbă rolul altor utilizatori

Primul cont creat devine automat `Admin`. Următoarele sunt `Member`.

**Statusuri task:** `todo` → `in_progress` → `done`

---

## 3. Arhitectură

```
                Browser (React SPA)
                      │  HTTPS, Authorization: Bearer <JWT>
                      ▼
 ┌──────────────────────────────────────────── VNet 10.20.0.0/16 ────────┐
 │   ┌──────────────────────┐  VNet integration (snet-app)               │
 │   │ App Service (B1)     │─────────────┐                              │
 │   │ FastAPI + SPA static │             ▼                              │
 │   └──┬──────┬──────┬─────┘    ┌──────────────────┐                    │
 │      │      │      │          │ Private Endpoint │──► Azure SQL       │
 │      │      │      │          │ (snet-pe)        │   (public access   │
 │      │      │      │          └──────────────────┘    dezactivat)     │
 └──────┼──────┼──────┼──────────────────────────────────────────────────┘
        │      │      └──► Key Vault (cheia JWT, connection string ACS)
        │      └─────────► Blob Storage (atașamente; download prin user delegation SAS)
        ▼
 ┌──────────────────┐        ┌──────────────────┐      ┌────────────────────────┐
 │ Service Bus      │───────►│ Azure Function   │─────►│ Communication Services │──► email
 │ queue:           │        │ (Flex Consump.)  │      │ Email                  │
 │ notifications    │        └──────────────────┘      └────────────────────────┘
 └──────────────────┘
   User-assigned Managed Identity: App Service + Function → SQL, Service Bus, Storage,
   Key Vault (RBAC, fără parole sau chei) · Application Insights: loguri și request-uri
```

**Fluxuri principale**
1. **Login:** utilizatorul trimite email + parolă la `POST /api/auth/login`. API-ul verifică hash-ul bcrypt și întoarce un JWT (HS256, valabil 60 min) semnat cu o cheie generată la deploy și ținută în Key Vault.
2. **Request API:** FastAPI validează JWT-ul (semnătură, expirare, issuer), încarcă utilizatorul din DB (rolul e citit din DB, deci o schimbare de rol se aplică imediat) și aplică regulile de autorizare.
3. **Acces date:** API-ul se conectează la Azure SQL prin Private Endpoint, autentificat cu Managed Identity (`Authentication=ActiveDirectoryMsi`), fără parolă în connection string.
4. **Notificare la asignare:** API-ul publică un mesaj `TaskAssigned` în Service Bus, iar Function-ul îl consumă și trimite email prin ACS.
5. **Reminder deadline:** la crearea sau modificarea unui task, API-ul programează un mesaj Service Bus (*scheduled message*) pentru `deadline − 24h`. `sequence_number`-ul se salvează în DB, ca mesajul să poată fi anulat dacă task-ul e finalizat, re-asignat, șters sau deadline-ul se schimbă.
6. **Atașamente:** upload prin API în Blob Storage. La download, API-ul verifică accesul și întoarce un link SAS read-only valabil 5 minute.

**De ce Function-ul nu e în VNet:** mesajul conține deja tot ce trebuie pentru email (destinatar, titlu task, link). Function-ul nu accesează DB-ul, deci poate rula pe Flex Consumption fără integrare VNet.

**De ce frontend-ul e servit de App Service:** abonamentul Azure for Students permite resurse doar în câteva regiuni europene, iar Static Web Apps nu e disponibil în ele. În plus, pe același domeniu nu mai e nevoie de CORS.

**De ce autentificare proprie și nu Entra ID pentru utilizatori:** tenant-ul universității nu permite studenților să creeze app registrations (`allowedToCreateApps = false`) sau tenant-uri noi. Entra ID e folosit pentru identitatea serviciilor (Managed Identity → SQL, Service Bus, Storage, Key Vault) și pentru admin-ul SQL.

---

## 4. Stack tehnic

| Componentă | Tehnologie |
|---|---|
| Backend API | Python 3.12, **FastAPI**, SQLAlchemy 2, Alembic (migrări), `pyodbc` (ODBC Driver 18) |
| Auth | `bcrypt` (parole), `PyJWT` (token-uri) |
| Frontend | **React 18 + Vite + TypeScript**, React Router |
| Worker | **Azure Functions** (Python, model v2), trigger Service Bus |
| Email | Azure Communication Services Email (domeniu gestionat Azure) |
| Azure SDK | `azure-identity`, `azure-servicebus`, `azure-storage-blob`, `azure-communication-email`, `azure-monitor-opentelemetry` |
| IaC | **Bicep** (module) + `az cli` |
| Teste | `pytest` (45 teste backend pe SQLite in-memory, 5 teste pentru Function) |

---

## 5. Resurse Azure

Toate resursele stau într-un **singur resource group** (`rg-taskflow-dev`), ca ștergerea să fie o singură comandă. Regiune: `austriaeast` (vezi secțiunea 14).

| Resursă | SKU / tier | Rol |
|---|---|---|
| App Service Plan + Web App | **B1** Linux (minim necesar pentru VNet integration) | API FastAPI + frontend |
| Azure SQL Database | **Basic** (5 DTU) | Date relaționale |
| Private Endpoint + Private DNS Zone `privatelink.database.windows.net` | — | Acces privat la SQL |
| Virtual Network | `snet-app` (delegat App Service), `snet-pe` (private endpoints) | Izolare rețea |
| Storage Account | Standard LRS, fără acces anonim, fără shared key | Atașamente + pachetul Function-ului |
| Service Bus Namespace | **Basic**, `disableLocalAuth` (fără SAS keys) | Coada `notifications` |
| Function App | **Flex Consumption** | Consumator notificări |
| Communication Services + Email Service | Pay-as-you-go, date în Europa | Trimitere email |
| Key Vault | Standard, RBAC | Cheia JWT, connection string ACS |
| Application Insights + Log Analytics | Pay-as-you-go | Loguri, request-uri, excepții |
| User-assigned Managed Identity | — | Identitatea App Service și Function |

---

## 6. Securitate

- **Rețea:** SQL are `publicNetworkAccess = Disabled` și e accesibil doar prin Private Endpoint din VNet. Tot traficul de ieșire al App Service trece prin VNet (`vnetRouteAllEnabled`), iar numele serverului SQL se rezolvă în IP-ul privat prin Private DNS.
- **Storage:** acces anonim dezactivat și `allowSharedKeyAccess = false`, deci nu există chei de cont utilizabile. Accesul se face doar cu identitate Entra (RBAC) sau cu user delegation SAS. Rețeaua publică rămâne permisă, pentru că Function-ul (fără VNet) și browser-ul (download prin SAS) trebuie să ajungă la el.
- **Identitate în loc de parole și chei:** API-ul și Function-ul folosesc o Managed Identity cu RBAC pe Service Bus (`Data Sender` / `Data Receiver`), Storage (`Blob Data Owner`, necesar și pentru user delegation SAS) și Key Vault (`Secrets User`). Service Bus are autentificarea cu SAS keys dezactivată.
- **SQL:** doar autentificare Entra (`azureADOnlyAuthentication = true`), fără user SQL cu parolă. Admin-ul Entra al serverului e contul care rulează deploy-ul. Managed Identity primește doar `db_datareader`, `db_datawriter` și `db_ddladmin` (pentru migrări).
- **Parole utilizatori:** hash bcrypt, niciodată în clar. Login-ul are rate limiting per IP + email (5 încercări greșite / 5 minute) și durată constantă indiferent dacă emailul există.
- **Token-uri:** JWT HS256 cu expirare de 60 min. Cheia de semnare e generată aleator pentru fiecare mediu nou, stă în Key Vault și ajunge în App Service printr-o referință `@Microsoft.KeyVault(...)`. Aplicația refuză să pornească în Azure cu cheia de dezvoltare.
- **Atașamente:** numele blob-ului nu conține niciodată input de la utilizator. Descărcarea se face prin **user delegation SAS** read-only, valabil 5 minute, cu `Content-Disposition: attachment`, generat doar după verificarea dreptului de acces. Limită de 10 MB per fișier.
- **API:** doar HTTPS (`httpsOnly`, TLS 1.2+, FTP dezactivat), header-e de securitate (CSP, HSTS, `X-Frame-Options`, `nosniff`), validare input cu Pydantic, `/docs` dezactivat în producție. Resursele altor proiecte întorc 404, nu 403, ca existența lor să nu fie dezvăluită.
- **Autorizare pe două niveluri:**
  - *Rol* (`Admin` / `Member`) pentru operații de administrare
  - *Resursă*: un `Member` vede doar proiectele în care e membru, verificat la fiecare request. Un assignee poate schimba doar statusul task-ului lui.
- **Secrete:** niciun secret în repo. Connection string-ul ACS e scris direct din Bicep în Key Vault, fără să treacă prin mașina locală.

---

## 7. Model de date

```
User          (id, email (unic), display_name, password_hash, role, created_at)
Project       (id, name, description, created_by → User, created_at)
ProjectMember (project_id → Project, user_id → User, added_at)        PK compus
Task          (id, project_id → Project, title, description, status,
               priority, deadline, assignee_id → User, created_by → User,
               reminder_seq_number, created_at, updated_at)
Comment       (id, task_id → Task, author_id → User, body, created_at)
Attachment    (id, task_id → Task, blob_name, file_name, content_type, size,
               uploaded_by → User, created_at)
```

Ștergerea unui proiect șterge în cascadă task-urile, comentariile și atașamentele (și blob-urile lor). Assignee-ul unui task trebuie să fie membru al proiectului. Scoaterea unui membru îi dezasignează task-urile.

---

## 8. API (FastAPI)

Toate rutele sunt sub `/api`.

| Metodă | Endpoint | Acces |
|---|---|---|
| POST | `/auth/register` | public |
| POST | `/auth/login` | public |
| GET | `/me` | autentificat |
| GET | `/users?search=` | Admin |
| PATCH | `/users/{id}` (rol) | Admin |
| GET | `/projects` | Member (doar ale lui) / Admin (toate) |
| POST | `/projects` | Admin |
| GET | `/projects/{id}` | membru proiect / Admin |
| PATCH / DELETE | `/projects/{id}` | Admin |
| GET | `/projects/{id}/members` | membru proiect / Admin |
| POST / DELETE | `/projects/{id}/members/{userId}` | Admin |
| GET | `/projects/{id}/tasks?status=&priority=&assignee=` | membru proiect / Admin |
| POST | `/projects/{id}/tasks` | Admin |
| GET | `/tasks/{id}` | membru proiect / Admin |
| PATCH | `/tasks/{id}` | Admin (orice câmp) / assignee (doar `status`) |
| DELETE | `/tasks/{id}` | Admin |
| GET / POST | `/tasks/{id}/comments` | membru proiect / Admin |
| GET / POST | `/tasks/{id}/attachments` | membru proiect / Admin |
| GET | `/attachments/{id}/download` | membru proiect / Admin → link SAS |
| DELETE | `/attachments/{id}` | cel care a încărcat / Admin |
| GET | `/health` | public |

Documentație automată la `/docs` (OpenAPI), activă doar local.

---

## 9. Mesaje în coadă

Coada: `notifications`

```json
{
  "type": "TaskAssigned | DeadlineReminder",
  "taskId": 42,
  "taskTitle": "Configurare Private Endpoint",
  "projectName": "Cloud Computing",
  "recipientEmail": "user@example.com",
  "recipientName": "Ana Popescu",
  "deadline": "2027-01-10T12:00:00Z",
  "link": "https://<app>.azurewebsites.net/tasks/42"
}
```

- `TaskAssigned`: trimis imediat la asignare sau re-asignare
- `DeadlineReminder`: programat (`scheduled_enqueue_time`) la `deadline − 24h`, anulat și reprogramat la `done`, la schimbarea deadline-ului, la re-asignare, la ștergerea task-ului sau la scoaterea assignee-ului din proiect. Dacă deadline-ul e la mai puțin de 24h în momentul programării, reminder-ul nu se mai trimite (email-ul `TaskAssigned` conține deja deadline-ul).
- Dacă trimiterea emailului eșuează, Function-ul aruncă excepție și Service Bus reîncearcă. După 10 încercări, mesajul ajunge în **dead-letter queue**, inspectabilă pentru debugging. Mesajele invalide sunt logate și ignorate.
- Dacă Service Bus nu e disponibil, request-ul API reușește oricum (modificarea task-ului e deja salvată), iar eroarea e logată.

---

## 10. Structura repo-ului

```
cloud computing/
├── README.md
├── infra/
│   ├── main.bicep                 # orchestrare module + outputs folosite de scripturi
│   ├── main.bicepparam
│   └── modules/                   # network, sql, storage, servicebus, appservice, function,
│                                  # communication, keyvault, monitoring, identity
├── scripts/
│   ├── deploy.sh                  # infra + secrete + user SQL pt MI + cod (API, frontend, Function)
│   ├── teardown.sh                # az group delete + purge Key Vault
│   └── check-private-sql.sh       # dovedește că SQL nu e accesibil din internet, dar e din VNet
├── backend/                       # FastAPI
│   ├── app/                       # main, config, db, models, schemas, security, deps,
│   │                              # observability, spa, routers/, services/
│   ├── alembic/                   # migrări
│   ├── tests/                     # pytest
│   ├── startup.sh                 # comanda de start pe App Service (migrări + gunicorn)
│   └── requirements.txt
├── functions/                     # Azure Function (Service Bus trigger → email)
│   ├── function_app.py
│   ├── email_content.py
│   └── tests/
└── frontend/                      # React + Vite + TS
    └── src/ (pages/, components/, api.ts, auth.tsx)
```

---

## 11. Rulare locală

Local nu e nevoie de Azure: DB-ul e SQLite, notificările sunt doar scrise în log, iar atașamentele sunt salvate pe disc (cu link-uri semnate HMAC care imită SAS-ul).

```bash
# backend
cd backend
python3.12 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
alembic upgrade head
uvicorn app.main:app --reload          # http://localhost:8000/docs

# frontend (alt terminal)
cd frontend && npm install && npm run dev   # http://localhost:5173 (proxy /api → :8000)

# teste
cd backend && pytest
cd functions && ../backend/.venv/bin/python -m pytest
```

---

## 12. Deployment

**Prerechizite:** Azure CLI (include Bicep), Python 3.12, Node 20+, `sqlcmd` (go-sqlcmd, `brew install sqlcmd`), `zip`, `rsync`, abonament Azure for Students și `az login`.

```bash
./scripts/deploy.sh               # ~15-20 minute pe un resource group gol
./scripts/check-private-sql.sh    # opțional: verifică izolarea bazei de date
./scripts/teardown.sh             # la finalul sesiunii de lucru: ȘTERGE TOT
```

**Ce face `deploy.sh`** (idempotent, se poate rula de mai multe ori):
1. Înregistrează resource provider-ii necesari și creează resource group-ul
2. `az deployment group create` cu `infra/main.bicep` (contul curent devine admin Entra pe SQL). Reîncearcă automat la erori tranzitorii de propagare
3. Generează cheia JWT și o pune în Key Vault (doar dacă nu există deja)
4. Creează user-ul SQL pentru Managed Identity (`CREATE USER ... FROM EXTERNAL PROVIDER WITH OBJECT_ID`): deschide temporar accesul public doar pentru IP-ul propriu, rulează scriptul SQL, apoi dezactivează la loc accesul public și șterge regula de firewall (și în caz de eroare, prin `trap`)
5. Construiește frontend-ul, îl împachetează împreună cu backend-ul și face deploy pe App Service (build remote). Migrările Alembic rulează la pornirea App Service-ului, care e în VNet și vede DB-ul privat
6. Așteaptă ca `/api/health` să raporteze `"database":"ok"`
7. Face deploy la Function (`az functionapp deployment source config-zip`, build remote)
8. Afișează URL-ul aplicației

**Ce face `teardown.sh`:** `az group delete --name rg-taskflow-dev --yes`, plus purge la Key Vault (soft-delete), ca numele să poată fi refolosit.

**Demo rapid după deploy:**
1. Deschide URL-ul afișat și creează un cont: primul cont devine Admin
2. Din altă fereastră (private) creează un al doilea cont: devine Member
3. Ca Admin: creează un proiect, adaugă membrul, creează un task asignat lui cu deadline peste câteva zile
4. Membrul primește email `TaskAssigned` (verifică și Spam, expeditorul e `DoNotReply@...azurecomm.net`), vede doar proiectul lui și poate schimba doar statusul task-ului
5. Adaugă un atașament și descarcă-l: link-ul duce la Blob Storage cu SAS
6. Rulează `./scripts/check-private-sql.sh`: conexiunea din internet e refuzată, cea din VNet merge

---

## 13. Cost și managementul creditului

| Resursă | Cost aproximativ |
|---|---|
| App Service B1 | ~13 $/lună (~0,018 $/oră) |
| Private Endpoint | ~7 $/lună (~0,01 $/oră) + trafic |
| SQL Database Basic | ~5 $/lună (~0,007 $/oră) |
| Service Bus Basic, Functions Flex Consumption, Key Vault, Storage | ~0 la volumul ăsta |
| ACS Email | cenți |

O sesiune de lucru de câteva ore costă câțiva cenți. Prețurile sunt orientative (Azure Pricing Calculator).

**Reguli:**
- Resursele trăiesc **doar cât lucrez**: `deploy.sh` → lucru → `teardown.sh`
- Fallback dacă se termină creditul: Azure Free Account

---

## 14. Constrângeri descoperite și cum au fost rezolvate

| Constrângere | Rezolvare |
|---|---|
| Tenant-ul universității nu permite app registrations / tenant-uri noi | Autentificare proprie (bcrypt + JWT). Entra ID folosit pentru Managed Identity și admin SQL |
| Policy pe abonament: regiuni permise doar `swedencentral`, `francecentral`, `germanywestcentral`, `austriaeast`, `denmarkeast` | Totul într-o singură regiune permisă. Frontend servit din App Service (Static Web Apps nu e disponibil în aceste regiuni) |
| App Service B1: fără capacitate în `swedencentral`, cotă 0 în `francecentral` / `germanywestcentral` | Regiune `austriaeast` (parametrul `LOCATION` din `deploy.sh`) |
| Oferta SQL serverless gratuită nu e disponibilă în `austriaeast` | SQL Basic (~5 $/lună, plătit doar cât există) |
| Crearea user-ului SQL pentru MI cere acces la DB, dar DB-ul e privat | Acces public deschis temporar doar pe IP-ul propriu în `deploy.sh`, apoi închis. Migrările rulează din App Service |
| Erori tranzitorii de propagare imediat după creare (VNet invizibil pentru Private DNS, server SQL invizibil pentru ARM) | Reîncercări automate în `deploy.sh` |

---

## 15. Plan de lucru

Fiecare task s-a încheiat cu un commit (`task N`) și push. Fiecare iterație care a creat resurse în Azure s-a încheiat cu `teardown.sh`.

| Task | Conținut | Status |
|---|---|---|
| 1 | README cu deciziile de design și lista de task-uri, `.gitignore` | ✅ |
| 2 | Adaptare la constrângerile tenant-ului + schelet Bicep (monitoring, identity, Key Vault) + `deploy.sh` / `teardown.sh` | ✅ |
| 3 | Schelet backend FastAPI: config, DB, `/health`, teste | ✅ |
| 4 | Modele SQLAlchemy + prima migrare Alembic | ✅ |
| 5 | Autentificare: register / login, bcrypt, JWT, rate limiting, `/me`, administrare utilizatori | ✅ |
| 6 | CRUD proiecte + membri, cu autorizare pe rol și resursă | ✅ |
| 7 | CRUD task-uri + filtre, assignee poate schimba doar statusul | ✅ |
| 8 | Comentarii | ✅ |
| 9 | Bicep: VNet, SQL privat, Private Endpoint + Private DNS | ✅ |
| 10 | Bicep: App Service + VNet integration + MI + Key Vault references. `deploy.sh`: user SQL pentru MI, deploy backend, migrări la startup | ✅ |
| 11 | Frontend React: login / register, layout, client API | ✅ |
| 12 | Frontend: proiecte, membri, task-uri, filtre, comentarii, utilizatori | ✅ |
| 13 | Frontend servit de App Service, build în `deploy.sh` | ✅ |
| 14 | Service Bus + publicare `TaskAssigned` din API | ✅ |
| 15 | Function + ACS Email | ✅ |
| 16 | Remindere programate (`DeadlineReminder`) cu anulare | ✅ |
| 17 | Atașamente: Blob Storage, upload prin API, download prin user delegation SAS | ✅ |
| 18 | Hardening: App Insights, header-e de securitate, verificare SQL privat | ✅ |
| 19 | Deploy de la zero testat end-to-end, README final | ✅ |

---

## 16. Checklist

- [x] Bicep: rețea, SQL privat, App Service, Storage, Service Bus, Function, ACS, Key Vault, monitoring
- [x] `deploy.sh` / `teardown.sh` funcționale de la zero
- [x] Backend: auth JWT, autorizare pe rol + resursă, CRUD complet, migrări, teste
- [x] Frontend: login, proiecte, task-uri, comentarii, atașamente, utilizatori
- [x] Notificări: asignare + reminder deadline, dead-letter
- [x] Verificare: SQL inaccesibil din internet (`scripts/check-private-sql.sh`)
