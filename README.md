# TaskFlow: gestionar de task-uri pe Azure

Proiect pentru cursul de Cloud Computing (FMI). O aplicație web de gestionare a proiectelor și task-urilor în echipă. Are autentificare și autorizare pe roluri, o bază de date privată (inaccesibilă din internet), notificări prin email trimise asincron printr-o coadă de mesaje și infrastructură descrisă complet ca cod.

---

## 1. Cerințe și cum sunt acoperite

| Cerință curs | Acoperire |
|---|---|
| Cel puțin o resursă compute | **Azure App Service** (API + frontend), **Azure Functions** (worker notificări) |
| Bază de date / object storage | **Azure SQL Database** (serverless) + **Blob Storage** (atașamente) |
| Aplicație securizată, DB neexpusă în internet | SQL cu acces public dezactivat, accesibil doar prin **Private Endpoint** din VNet. Conectare cu **Managed Identity** (Entra ID), fără parole. Secretele stau în **Key Vault**. |
| Autentificare | Cont cu email + parolă (hash **bcrypt**), token **JWT** semnat cu o cheie din Key Vault |
| Autorizare | Roluri `Admin` / `Member` + reguli la nivel de resursă (doar membrii unui proiect îi văd task-urile) |
| Coadă de mesaje | **Azure Service Bus** (queue). API-ul publică evenimente, iar Function-ul le consumă și trimite email. |
| Deployment scriptat | **Bicep** + scripturi `az cli` (`deploy.sh` / `teardown.sh`) |
| Nu „Hello World” | CRUD proiecte, task-uri, comentarii, atașamente, statusuri, filtrare, roluri, remindere programate |

---

## 2. Funcționalități

**Utilizator `Member`**
- Își creează cont și se loghează
- Vede proiectele în care este membru
- Vede și filtrează task-urile (status, prioritate, assignee) și actualizează statusul task-urilor asignate lui
- Adaugă comentarii și atașamente la task-uri
- Primește email când i se asignează un task și cu 24h înainte de deadline

**Utilizator `Admin`** (toate drepturile `Member`, plus)
- Creează, editează și șterge proiecte
- Adaugă sau scoate membri din proiecte
- Creează task-uri, le editează și le asignează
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
 ┌──────────────────────────────────────────── VNet ─────────────────────┐
 │   ┌──────────────────────┐  VNet integration                          │
 │   │ App Service (B1)     │─────────────┐                              │
 │   │ FastAPI + SPA static │             ▼                              │
 │   └──┬──────┬──────┬─────┘    ┌──────────────────┐                    │
 │      │      │      │          │ Private Endpoint │──► Azure SQL       │
 │      │      │      │          └──────────────────┘   (public access   │
 │      │      │      │                                  dezactivat)     │
 └──────┼──────┼──────┼──────────────────────────────────────────────────┘
        │      │      └──► Key Vault (cheia JWT, connection string ACS)
        │      └─────────► Blob Storage (atașamente; download prin SAS)
        ▼
 ┌──────────────────┐        ┌──────────────────┐      ┌────────────────────────┐
 │ Service Bus      │───────►│ Azure Function   │─────►│ Communication Services │──► email
 │ queue:           │        │ (Flex Consump.)  │      │ Email                  │
 │ notifications    │        └──────────────────┘      └────────────────────────┘
 └──────────────────┘
        User-assigned Managed Identity: App Service + Function → SQL, Service Bus,
        Storage, Key Vault (RBAC, fără parole) · Application Insights: loguri
```

**Fluxuri principale**
1. **Login:** utilizatorul trimite email + parolă la `POST /api/auth/login`. API-ul verifică hash-ul bcrypt și întoarce un JWT (HS256, valabil 60 min) semnat cu o cheie generată la deploy și ținută în Key Vault.
2. **Request API:** FastAPI validează JWT-ul (semnătură, expirare, issuer), încarcă utilizatorul din DB și aplică regulile de autorizare (rol + apartenența la proiect).
3. **Acces date:** API-ul se conectează la Azure SQL prin Private Endpoint, autentificat cu Managed Identity (Entra auth pe SQL), fără parolă în connection string.
4. **Notificare la asignare:** API-ul publică un mesaj `TaskAssigned` în Service Bus, iar Function-ul îl consumă și trimite email prin ACS.
5. **Reminder deadline:** la crearea sau modificarea unui task, API-ul programează un mesaj Service Bus (*scheduled message*) pentru `deadline − 24h`. `sequence_number`-ul se salvează în DB, ca mesajul să poată fi anulat dacă task-ul e finalizat, re-asignat sau deadline-ul se schimbă.

**De ce Function-ul nu e în VNet:** mesajul conține deja tot ce trebuie pentru email (destinatar, titlu task, link). Function-ul nu accesează DB-ul, deci poate rula pe Flex Consumption fără integrare VNet.

**De ce frontend-ul e servit de App Service:** abonamentul Azure for Students permite resurse doar în câteva regiuni europene (vezi secțiunea 14), iar Static Web Apps nu e disponibil în ele. În plus, pe același domeniu nu mai e nevoie de CORS.

**De ce autentificare proprie și nu Entra ID pentru utilizatori:** tenant-ul universității nu permite studenților să creeze app registrations (`allowedToCreateApps = false`) sau tenant-uri noi. Entra ID rămâne folosit pentru identitatea serviciilor (Managed Identity → SQL, Service Bus, Storage, Key Vault).

---

## 4. Stack tehnic

| Componentă | Tehnologie |
|---|---|
| Backend API | Python 3.12, **FastAPI**, SQLAlchemy 2, Alembic (migrări), `pyodbc` |
| Auth | `bcrypt` (parole), `PyJWT` (token-uri) |
| Frontend | **React + Vite + TypeScript** |
| Worker | **Azure Functions** (Python, model v2), trigger Service Bus |
| Email | Azure Communication Services Email (domeniu gestionat Azure) |
| IaC | **Bicep** (module) + `az cli` |
| Monitorizare | Application Insights |
| Teste | `pytest` (SQLite in-memory) |

---

## 5. Resurse Azure

Toate resursele stau într-un **singur resource group** (`rg-taskflow-dev`), ca ștergerea să fie o singură comandă. Regiune: `swedencentral`.

| Resursă | SKU / tier | Rol |
|---|---|---|
| App Service Plan + Web App | **B1** Linux (minim necesar pentru VNet integration) | API FastAPI + frontend |
| Azure SQL Database | **Serverless** GP, free offer (auto-pause la epuizarea limitei gratuite) | Date relaționale |
| Private Endpoint + Private DNS Zone | — | Acces privat la SQL |
| Virtual Network | `snet-app` (delegat App Service), `snet-pe` (private endpoints) | Izolare rețea |
| Storage Account | Standard LRS, fără acces anonim, fără shared key (doar Entra / user delegation SAS) | Atașamente + storage-ul Function-ului |
| Service Bus Namespace | **Basic** (queue + scheduled messages + dead-letter) | Coada `notifications` |
| Function App | **Flex Consumption** | Consumator notificări |
| Communication Services + Email Service | Pay-as-you-go | Trimitere email |
| Key Vault | Standard, RBAC | Cheia JWT, connection string ACS |
| Application Insights + Log Analytics | Pay-as-you-go | Loguri |
| User-assigned Managed Identity | — | Identitatea App Service și Function → SQL, Service Bus, Storage, Key Vault |

---

## 6. Securitate

- **Rețea:** SQL are `publicNetworkAccess = Disabled` și e accesibil doar prin Private Endpoint din VNet. Tot traficul de ieșire al App Service trece prin VNet (`vnetRouteAllEnabled`).
- **Storage:** acces anonim dezactivat și `allowSharedKeyAccess = false`, deci nu există chei de cont utilizabile. Accesul se face doar cu identitate Entra (RBAC) sau cu user delegation SAS. Rețeaua publică rămâne permisă, pentru că Function-ul (fără VNet) și browser-ul (download prin SAS) trebuie să ajungă la el.
- **Identitate în loc de parole:** API-ul și Function-ul folosesc o Managed Identity cu RBAC pe Service Bus (`Data Sender` / `Data Receiver`), Storage (`Blob Data Owner`, necesar și pentru user delegation SAS) și Key Vault (`Secrets User`). Pe SQL, identitatea e creată ca user Entra cu drepturi minime (`db_datareader`, `db_datawriter`, `db_ddladmin` pentru migrări).
- **SQL:** doar autentificare Entra (`azureADOnlyAuthentication = true`), fără user SQL cu parolă. Admin-ul Entra al serverului e contul care rulează deploy-ul.
- **Parole utilizatori:** hash bcrypt, niciodată în clar. Login-ul are rate limiting per IP + email, contra brute-force.
- **Token-uri:** JWT HS256 cu expirare de 60 min. Cheia de semnare e generată aleator la fiecare deploy, stă în Key Vault și ajunge în App Service printr-o referință `@Microsoft.KeyVault(...)`.
- **Atașamente:** descărcarea se face prin **user delegation SAS** valabil 5 minute, generat de API doar după verificarea dreptului de acces.
- **API:** doar HTTPS, header-e de securitate, validare input cu Pydantic, `/docs` dezactivat în producție.
- **Autorizare pe două niveluri:**
  - *Rol* (`Admin` / `Member`) pentru operații de administrare
  - *Resursă*: un `Member` vede doar proiectele în care e membru, verificat la fiecare request
- **Secrete:** niciun secret în repo.

---

## 7. Model de date

```
User          (id, email (unic), display_name, password_hash, role, created_at)
Project       (id, name, description, created_by → User, created_at)
ProjectMember (project_id → Project, user_id → User)            PK compus
Task          (id, project_id → Project, title, description, status,
               priority, deadline, assignee_id → User, created_by → User,
               reminder_seq_number, created_at, updated_at)
Comment       (id, task_id → Task, author_id → User, body, created_at)
Attachment    (id, task_id → Task, blob_name, file_name, content_type, size,
               uploaded_by → User, created_at)
```

Un Admin poate adăuga în proiect orice utilizator care are cont (căutat după nume sau email). Assignee-ul unui task trebuie să fie membru al proiectului.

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
| GET | `/attachments/{id}/download` | membru proiect / Admin → SAS URL |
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
- `DeadlineReminder`: programat (`scheduled_enqueue_time`) la `deadline − 24h`, anulat și reprogramat la `done`, la schimbarea deadline-ului sau la re-asignare. Dacă deadline-ul e la mai puțin de 24h în momentul programării, reminder-ul nu se mai trimite (email-ul `TaskAssigned` conține deja deadline-ul).
- După 10 încercări eșuate, mesajele ajung în **dead-letter queue**, inspectabilă pentru debugging

---

## 10. Structura repo-ului

```
cloud computing/
├── README.md
├── infra/
│   ├── main.bicep                 # orchestrare module
│   ├── main.bicepparam            # parametri (location, prefix, ...)
│   └── modules/                   # network, sql, storage, servicebus, appservice,
│                                  # function, communication, keyvault, monitoring, identity
├── scripts/
│   ├── deploy.sh                  # infra + secrete + user SQL pt MI + cod
│   ├── teardown.sh                # az group delete + purge Key Vault
│   └── check-private-sql.sh       # verifică faptul că SQL nu e accesibil din internet
├── backend/                       # FastAPI
│   ├── app/ (main.py, config.py, db.py, models.py, security.py, deps.py, routers/, services/)
│   ├── alembic/
│   ├── tests/
│   └── requirements.txt
├── functions/                     # Azure Function (Service Bus trigger)
└── frontend/                      # React + Vite + TS
```

---

## 11. Rulare locală

```bash
# backend (SQLite local, fără Azure)
cd backend
python3.12 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
alembic upgrade head
uvicorn app.main:app --reload          # http://localhost:8000/docs

# frontend
cd frontend && npm install && npm run dev   # http://localhost:5173 (proxy /api → :8000)

# teste
cd backend && pytest
```

Local, fără `SERVICEBUS_NAMESPACE` configurat, notificările sunt doar scrise în log. Fără `STORAGE_ACCOUNT`, atașamentele sunt salvate pe disc.

---

## 12. Deployment

**Prerechizite:** Azure CLI (include Bicep), Python 3.12, Node 20+, `sqlcmd` (go-sqlcmd), abonament Azure for Students, `az login`.

```bash
# la fiecare iterație de lucru
./scripts/deploy.sh

# la finalul iterației: ȘTERGE TOT
./scripts/teardown.sh
```

**Ce face `deploy.sh`:**
1. `az group create` pentru resource group
2. `az deployment group create` cu `infra/main.bicep` (contul curent devine admin Entra pe SQL)
3. Generează cheia JWT și o pune în Key Vault
4. Creează user-ul SQL pentru Managed Identity (`CREATE USER ... FROM EXTERNAL PROVIDER`): deschide temporar accesul public doar pentru IP-ul propriu, rulează scriptul SQL, apoi dezactivează la loc accesul public
5. Construiește frontend-ul și face deploy la backend + frontend pe App Service (`az webapp deploy`). Migrările Alembic rulează la pornirea App Service-ului, care e în VNet și vede DB-ul privat
6. Face deploy la Function (`az functionapp deployment source config-zip`, build remote)
7. Afișează URL-ul aplicației

**Ce face `teardown.sh`:** `az group delete --name rg-taskflow-dev --yes`, plus purge la Key Vault (soft-delete), ca numele să poată fi refolosit.

---

## 13. Cost și managementul creditului

| Resursă | Cost aproximativ |
|---|---|
| App Service B1 | ~13 $/lună (se plătește pe oră) |
| Private Endpoint | ~7 $/lună + trafic |
| SQL Serverless (free offer) | 0 în limita gratuită lunară |
| Service Bus Basic, Functions Flex Consumption, Key Vault, Storage | ~0 la volumul ăsta |
| ACS Email | cenți |

Prețurile sunt orientative și trebuie verificate în Azure Pricing Calculator.

**Reguli:**
- Resursele trăiesc **doar cât lucrez**: `deploy.sh` → lucru → `teardown.sh`
- Fallback dacă se termină creditul: Azure Free Account

---

## 14. Riscuri și constrângeri descoperite

| Risc / constrângere | Mitigare |
|---|---|
| Tenant-ul universității nu permite app registrations / tenant-uri noi | Autentificare proprie (bcrypt + JWT). Entra ID folosit doar pentru Managed Identity |
| Policy pe abonament: regiuni permise doar `swedencentral`, `francecentral`, `germanywestcentral`, `austriaeast`, `denmarkeast` | Totul în `swedencentral`. Frontend servit din App Service (Static Web Apps nu e disponibil în aceste regiuni) |
| Crearea user-ului SQL pentru MI cere acces la DB, dar DB-ul e privat | Acces public deschis temporar doar pe IP-ul propriu în `deploy.sh`, apoi închis. Migrările rulează din App Service |
| Private Endpoint + DNS greu de depanat | Private DNS Zone legată de VNet + `vnetRouteAllEnabled` |
| Domeniul de email ACS are limite de trimitere | Domeniu gestionat Azure e suficient pentru demo |
| Se consumă creditul | Teardown disciplinat + SQL free offer |

---

## 15. Plan de lucru

Lucrul e împărțit în task-uri numerotate. Fiecare task se încheie cu un commit (`task N`) și push. Fiecare iterație care a creat resurse în Azure se încheie cu `teardown.sh`.

| Task | Conținut |
|---|---|
| 1 | README cu deciziile de design și lista de task-uri, `.gitignore` |
| 2 | Adaptare la constrângerile tenant-ului (auth proprie, regiuni, frontend pe App Service) + schelet Bicep (monitoring, identity, Key Vault) + `deploy.sh` / `teardown.sh` |
| 3 | Schelet backend FastAPI: config, DB, `/health`, teste |
| 4 | Modele SQLAlchemy + prima migrare Alembic |
| 5 | Autentificare: register / login, bcrypt, JWT, rate limiting, `/me`, administrare utilizatori |
| 6 | CRUD proiecte + membri, cu autorizare pe rol și resursă |
| 7 | CRUD task-uri + filtre, assignee poate schimba doar statusul |
| 8 | Comentarii |
| 9 | Bicep: VNet, SQL serverless privat, Private Endpoint + Private DNS |
| 10 | Bicep: App Service + VNet integration + MI + Key Vault references. `deploy.sh`: user SQL pentru MI, deploy backend, migrări la startup |
| 11 | Frontend React: login / register, layout, client API |
| 12 | Frontend: proiecte, membri, task-uri, filtre, comentarii, utilizatori |
| 13 | Frontend servit de App Service, build în `deploy.sh` |
| 14 | Service Bus + publicare `TaskAssigned` din API |
| 15 | Function + ACS Email |
| 16 | Remindere programate (`DeadlineReminder`) cu anulare |
| 17 | Atașamente: Blob Storage, upload prin API, download prin user delegation SAS |
| 18 | Hardening: App Insights, header-e de securitate, verificare SQL privat |
| 19 | Deploy de la zero testat end-to-end, README final |

---

## 16. Checklist

- [ ] Bicep: rețea, SQL privat, App Service, Storage, Service Bus, Function, ACS, Key Vault, monitoring
- [ ] `deploy.sh` / `teardown.sh` funcționale de la zero
- [ ] Backend: auth JWT, autorizare pe rol + resursă, CRUD complet, migrări, teste
- [ ] Frontend: login, proiecte, task-uri, comentarii, atașamente, utilizatori
- [ ] Notificări: asignare + reminder deadline, dead-letter
- [ ] Verificare: SQL inaccesibil din internet (test din afara VNet)
- [ ] Demo
