# NutriLens AI

**NutriLens AI** is a React + FastAPI application for identifying packaged foods, retrieving product-specific nutrition facts, and generating AI-assisted nutrition insights. Users can search by product name or upload a food-package image. The application prioritizes **verified product identity and source-grounded nutrition data** over guesses based on similar foods.

> **Development status:** Active development. Core capabilities include image-based product identification, multi-stage barcode extraction, hybrid product discovery, parallel nutrition retrieval, ingredient and additive processing, secure website extraction, and AI-assisted nutrition analysis. Amazon Cognito email registration, login and logout, together with backend JWT validation, are implemented and functionally tested locally. Persistent customer-specific chat history, production security hardening, cloud deployment and scalability enhancements remain planned.

## Features

- **User authentication and API access control:** Amazon Cognito managed login using OAuth 2.0 Authorization Code with PKCE and OpenID Connect; React authentication gate, profile menu and logout; FastAPI access-token validation using RS256 and cached JWKS.

- **Hybrid product discovery:** Open Food Facts catalog search first; Brave Search fallback when no catalog candidates are available or the catalog is unavailable.
- **Image recognition:** Classify food-package images and extract visible names, brands, variants, barcodes, ingredients and nutrition labels. Select individual products when multiple packages appear in one image.
- **Barcode extraction:** Decode the original image with ZXing-C++, localize barcode regions using OpenCV, retry ZXing on crops, and fall back to PaddleOCR. Validate GTIN checksums, deduplicate candidates and avoid automatic assignment when candidates conflict or multiple products are present.
- **Ingredient processing:** Parse ingredient declarations into nested components, percentages where available, INS additive codes and ingredient-level allergen mentions. Extracted evidence is not proof of label accuracy or additive safety.
- **Identity confirmation:** Review extracted package information, attempt exact-barcode lookup, fall back to name search when needed, and explicitly confirm a catalog or website candidate.
- **Parallel nutrition retrieval:** Retrieve Open Food Facts and USDA FoodData Central records concurrently, verify exact barcode matches, normalize supported nutrients and consolidate with provenance and conflict checks.
- **Website extraction:** Discover product pages, extract HTML and structured product metadata, validate product identity and retain evidence for reported ingredients, nutrients, additives and allergens.
- **Defensive web fetching:** HTTPS-only requests, public-IP checks, DNS pinning, TLS verification, redirect revalidation, bounded fetch attempts, response-size limits, caching and HTTP 429 cooldowns.
- **Grounded AI analysis:** Separate barcode and website analysis paths. Website analysis supports ingredient-only, nutrition-only, combined and limited-data modes, with structured output validation and explicit uncertainty.
- **Allergen classification:** Distinguish declared presence, possible presence, unverified free-from claims and uncertain claims. Missing declarations do not establish safety.
- **Conversational nutrition Q&A:** Route food-related questions and product searches, using confirmed product context and bounded recent conversation history.
- **Compact React interface:** Product selection, nutrition snapshots, expandable tables and source evidence, loading states and graceful analysis failure handling.

## System architecture and data flows

The application is organized into modular pipelines. The overview shows the major components; the following diagrams describe each processing path independently.

### 1. High-level system architecture

```mermaid
flowchart TD
    UI["<b>React conversational UI</b><br/>Text search · Image upload"] --> AUTH["<b>JWT access control</b><br/>FastAPI dependency"]
    UI <-->|Managed login| COG["<b>Amazon Cognito</b><br/>User pool · OIDC"]
    COG -.->|Public JWKS| AUTH
    AUTH --> API["<b>FastAPI backend</b>"]
    API --> IMG["<b>Image intelligence</b><br/>GPT-4.1-mini<br/>ZXing · OpenCV<br/>PaddleOCR"]
    API --> DISC["<b>Product discovery</b><br/>Open Food Facts<br/>Brave Search<br/>Web extraction"]
    API --> NUT["<b>Nutrition engine</b><br/>OFF + USDA<br/>Normalization<br/>Consolidation"]
    IMG --> AI["<b>AI analysis and validation</b><br/>GPT-4o-mini · Structured output"]
    DISC --> AI
    NUT --> AI
    AI --> OUT["<b>Nutrition insights and source evidence</b>"]
    classDef ui fill:#eef2f7,stroke:#64748b,color:#172033,stroke-width:2px;
    classDef api fill:#dcefee,stroke:#0d9488,color:#172033,stroke-width:2px;
    classDef service fill:#e8effa,stroke:#64748b,color:#172033,stroke-width:2px;
    classDef analysis fill:#f0eafa,stroke:#8b5cf6,color:#172033,stroke-width:2px;
    classDef result fill:#e3f3e9,stroke:#16a34a,color:#172033,stroke-width:2px;
    class UI ui;
    class API,AUTH api;
    class COG service;
    class IMG,DISC,NUT service;
    class AI analysis;
    class OUT result;
```

This conceptual overview groups the major processing capabilities; the branches do not imply that all three execute concurrently for every request. The detailed flows below show the actual routing, product confirmation and source-specific analysis paths.

### 2. Image identification and barcode extraction

```mermaid
flowchart TD
    A[Package image upload] --> B[File validation and vision classification]
    B --> C{Relevant food image?}
    C -->|No| D[Return relevance feedback]
    C -->|Yes| E[GPT-4.1-mini visible label extraction]
    E --> F[ZXing original image]
    F --> G{Valid candidates?}
    G -->|No| H[OpenCV localization]
    H --> I[ZXing localized crops]
    I --> J{Valid candidates?}
    J -->|No| K[PaddleOCR fallback]
    G -->|Yes| L[GTIN validation and candidate association]
    J -->|Yes| L
    K --> L
    L --> M[Package review with barcode or vision-only identity]

    classDef input fill:#eef2f7,stroke:#64748b,color:#172033,stroke-width:2px;
    classDef backend fill:#dcefee,stroke:#0d9488,color:#172033,stroke-width:2px;
    classDef ai fill:#f0eafa,stroke:#8b5cf6,color:#172033,stroke-width:2px;
    classDef data fill:#e8effa,stroke:#64748b,color:#172033,stroke-width:2px;
    classDef decision fill:#fff4db,stroke:#d97706,color:#172033,stroke-width:2px;
    classDef error fill:#fee2e2,stroke:#dc2626,color:#172033,stroke-width:2px;
    classDef output fill:#e3f3e9,stroke:#16a34a,color:#172033,stroke-width:2px;
    class A input;
    class B,L backend;
    class E,K ai;
    class F,H,I data;
    class C,G,J decision;
    class D error;
    class M output;
```

Checksum validity is not identity verification. Conflicts and multiple-product images prevent automatic barcode association; missing barcodes preserve the name-search path.

### 3. Hybrid product discovery and confirmation

```mermaid
flowchart TD
    A[Text query or extracted product identity] --> B{Barcode available?}
    B -->|Yes| C[Exact barcode lookup]
    B -->|No| D[Open Food Facts name search]
    C --> E{Candidate found?}
    E -->|No or unavailable| D
    E -->|Yes| H[Display catalog candidates]
    D --> F{Candidates found?}
    F -->|Yes| H
    F -->|No or unavailable| G[Website fallback]
    G --> W[Display website candidates]
    H --> I[User confirms catalog product]
    W --> J[User confirms potential website match]
    I --> N[Barcode nutrition pipeline]
    J --> P[Website nutrition pipeline]

    classDef input fill:#eef2f7,stroke:#64748b,color:#172033,stroke-width:2px;
    classDef decision fill:#fff4db,stroke:#d97706,color:#172033,stroke-width:2px;
    classDef data fill:#e8effa,stroke:#64748b,color:#172033,stroke-width:2px;
    classDef fallback fill:#fff4db,stroke:#d97706,color:#172033,stroke-width:2px;
    classDef output fill:#e3f3e9,stroke:#16a34a,color:#172033,stroke-width:2px;
    classDef backend fill:#dcefee,stroke:#0d9488,color:#172033,stroke-width:2px;
    class A,H,W input;
    class B,E,F decision;
    class C,D data;
    class G fallback;
    class I,J output;
    class N,P backend;
```

### 4. Website fallback and analysis

```mermaid
flowchart TD
    A[Catalog search unsuccessful] --> B[Brave Search discovery and ranking]
    B --> C[Defensive HTTPS fetching]
    C --> D[HTML and structured metadata extraction]
    D --> E[Identity and source evidence validation]
    E --> F[Display potential website candidates]
    F --> G[User confirmation]
    G --> H[Server-side candidate lookup]
    H --> I[Mode-specific GPT-4o-mini analysis]
    I --> J[Output validation and source-specific report]

    classDef input fill:#eef2f7,stroke:#64748b,color:#172033,stroke-width:2px;
    classDef data fill:#e8effa,stroke:#64748b,color:#172033,stroke-width:2px;
    classDef backend fill:#dcefee,stroke:#0d9488,color:#172033,stroke-width:2px;
    classDef ai fill:#f0eafa,stroke:#8b5cf6,color:#172033,stroke-width:2px;
    classDef output fill:#e3f3e9,stroke:#16a34a,color:#172033,stroke-width:2px;
    class A,F,G input;
    class B,D data;
    class C,E,H backend;
    class I ai;
    class J output;
```

Website candidates remain unverified after user confirmation. Confirmation establishes intended product identity, not the accuracy of website claims.

### 5. Parallel nutrition retrieval and consolidation

```mermaid
flowchart TD
    A[Confirmed catalog barcode] --> B[Parallel retrieval]
    B --> C[Open Food Facts API]
    B --> D[USDA FoodData Central API]
    C --> E[Exact barcode verification]
    D --> E
    E --> F[Nutrient normalization]
    F --> G[Consolidation with provenance and conflict checks]
    G --> H[Grounded LLM payload]
    H --> I[GPT-4o-mini structured analysis]
    I --> J[Output validation]
    J --> K[Nutrition report and source information]

    classDef input fill:#eef2f7,stroke:#64748b,color:#172033,stroke-width:2px;
    classDef backend fill:#dcefee,stroke:#0d9488,color:#172033,stroke-width:2px;
    classDef data fill:#e8effa,stroke:#64748b,color:#172033,stroke-width:2px;
    classDef ai fill:#f0eafa,stroke:#8b5cf6,color:#172033,stroke-width:2px;
    classDef output fill:#e3f3e9,stroke:#16a34a,color:#172033,stroke-width:2px;
    class A input;
    class B,E,F,G,H,J backend;
    class C,D data;
    class I ai;
    class K output;
```

### 6. Ingredient, additive and allergen processing

```mermaid
flowchart TD
    A[Source ingredient declaration] --> B[Text cleaning and deterministic parsing]
    B --> C[Nested ingredients and percentages]
    B --> D[INS code extraction and reference mapping]
    B --> E[Ingredient-level allergen mentions]
    C --> F[Structured source-specific evidence]
    D --> F
    E --> F

    classDef input fill:#eef2f7,stroke:#64748b,color:#172033,stroke-width:2px;
    classDef backend fill:#dcefee,stroke:#0d9488,color:#172033,stroke-width:2px;
    classDef data fill:#e8effa,stroke:#64748b,color:#172033,stroke-width:2px;
    classDef output fill:#e3f3e9,stroke:#16a34a,color:#172033,stroke-width:2px;
    class A input;
    class B backend;
    class C,D,E data;
    class F output;
```

Ingredient mentions are distinct from explicit allergen declarations. Cross-source ingredient and additive consolidation remains planned.

### 7. User authentication and authorization workflow

```mermaid
flowchart TD
    A[Open NutriLens AI] --> B{Authenticated session?}
    B -->|No| C[Sign in or create account]
    C --> D[Amazon Cognito managed login]
    D --> E[Email registration or sign in]
    E --> F[Authorization code callback]
    F --> G[OIDC client exchanges code using PKCE]
    G --> H[Authenticated React application]
    B -->|Yes| H
    H --> I[Search, upload or nutrition question]
    I --> J[authenticatedFetch adds Bearer access token]
    J --> K[FastAPI HTTPBearer and get_current_user]
    L[Cognito public JWKS] -.-> K
    K --> M{Valid access token?}
    M -->|Yes| N[Execute protected endpoint]
    M -->|No| O[401 Unauthorized]
    N --> P[Display result]
    H --> Q[Profile menu and logout]
    Q --> R[Clear local OIDC user and redirect to Cognito logout]
    R --> A

    classDef input fill:#eef2f7,stroke:#64748b,color:#172033,stroke-width:2px;
    classDef backend fill:#dcefee,stroke:#0d9488,color:#172033,stroke-width:2px;
    classDef data fill:#e8effa,stroke:#64748b,color:#172033,stroke-width:2px;
    classDef decision fill:#fff4db,stroke:#d97706,color:#172033,stroke-width:2px;
    classDef error fill:#fee2e2,stroke:#dc2626,color:#172033,stroke-width:2px;
    classDef output fill:#e3f3e9,stroke:#16a34a,color:#172033,stroke-width:2px;
    class A,C,H,I,Q input;
    class D,E,F,G,L,R data;
    class J,K,N backend;
    class B,M decision;
    class O error;
    class P output;
```

**User experience:** New users register through Cognito managed login and complete any required email verification. Returning users sign in. The React authentication gate opens the application after authentication. Users can search products, upload images, ask nutrition questions and sign out through the profile menu.

**Frontend:** `react-oidc-context` and `oidc-client-ts` handle the OIDC authorization-code flow with PKCE. The shared `authenticatedFetch()` wrapper attaches the access token to protected API requests as `Authorization: Bearer <access_token>`. The ID token represents user identity; the access token is used for API access.

**Backend:** `auth_service.py` uses FastAPI `HTTPBearer` and `Depends(get_current_user)` to enforce authentication on all seven functional endpoints. PyJWT selects the Cognito public signing key using the JWT `kid`, verifies the RS256 signature and issuer, checks expiration and required claims, and explicitly validates `token_use=access` and the configured `client_id`. Public keys are retrieved from the user pool JWKS endpoint and cached for five minutes per process. The stable Cognito `sub` claim identifies the authenticated user. Missing or invalid tokens return HTTP 401; JWKS connection failures return HTTP 503.

**Authorization boundary:** The current policy grants authenticated users access to the functional APIs. Role-based permissions, customer-specific resource ownership and cross-user isolation are not implemented. Logout clears the local user and redirects to Cognito logout; it does not guarantee immediate rejection of previously issued access tokens by the backend.

## Technology stack

| Layer | Technology |
| --- | --- |
| Frontend | React, Vite, JavaScript, CSS |
| Backend | Python, FastAPI |
| Authentication | Amazon Cognito user pool, OAuth 2.0 Authorization Code with PKCE, OpenID Connect |
| Frontend authentication | `react-oidc-context`, `oidc-client-ts` |
| API access control | PyJWT with cryptography, RS256, JWKS, FastAPI HTTPBearer |
| Product catalog | Open Food Facts |
| Additional nutrition source | USDA FoodData Central |
| Web discovery | Brave Search API |
| Web extraction | Beautiful Soup, Python HTTP/TLS and DNS utilities |
| Website AI analysis | OpenAI API (`gpt-4o-mini`) |
| Image extraction | OpenAI API (`gpt-4.1-mini` used in the image-extraction workflow) |
| Grounded nutrition analysis | OpenAI API (`gpt-4o-mini` used in the verified-nutrition workflow) |
| Barcode decoding | ZXing-C++ (`zxing-cpp`) |
| Image processing | OpenCV, Pillow, NumPy |
| OCR fallback | PaddleOCR 3.3.0, PaddlePaddle 3.3.0 (CPU) |
| Ingredient processing | Deterministic nested parsing, INS reference mapping and allergen mentions |
| Networking | REST/JSON, multipart uploads, `requests` and `httpx` |
| Nutrition processing | Python normalization, barcode verification, consolidation, and output validation |

## Repository structure

```text
NutriLens-AI/
├── backend/
│   ├── main.py                      # FastAPI routes and authentication dependencies
│   ├── auth_service.py              # Cognito access-token validation and JWKS cache
│   ├── food_catalog.py              # Catalog search and barcode details
│   ├── vision_service.py            # Image relevance classification
│   ├── product_extraction.py        # Visible package information extraction
│   ├── barcode_pipeline.py          # Staged barcode discovery and association
│   ├── barcode_extractor.py         # ZXing decoding and GTIN validation
│   ├── barcode_localizer.py         # OpenCV region proposals
│   ├── barcode_ocr.py               # PaddleOCR fallback CLI
│   ├── image_preprocessor.py        # Standalone image preprocessing utility
│   ├── ingredient_processor.py      # Nested ingredients, INS codes, allergens
│   ├── catalog_search_flow.py       # Full query and relaxed-name fallback
│   ├── product_matching.py          # Product matching helpers
│   ├── nutrition_analysis.py        # Image-label analysis workflow
│   ├── nutrition_sources.py         # Parallel OFF / USDA requests
│   ├── nutrition_normalizer.py      # Common nutrient representation
│   ├── nutrition_verifier.py        # Product/barcode verification
│   ├── nutrition_consolidator.py    # Source consolidation
│   ├── nutrition_llm_payload.py     # Grounded LLM input
│   ├── nutrition_llm_analyzer.py    # Structured GPT analysis
│   ├── nutrition_llm_validator.py   # Output validation
│   ├── nutrition_pipeline.py        # End-to-end nutrition workflow
│   ├── secure_web_fetch.py          # Defensive HTTPS fetching and cache
│   ├── web_product_search.py        # Brave Search discovery and ranking
│   ├── web_content_extractor.py    # HTML and structured metadata extraction
│   ├── web_product_validator.py     # Identity and evidence validation
│   ├── web_fallback_pipeline.py     # Website discovery orchestration
│   ├── web_nutrition_pipeline.py    # Candidate cache and website AI analysis
│   ├── requirements_ocr.txt         # Separate OCR dependencies (create if absent)
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── App.jsx                  # Chat, search, authenticated requests and profile menu
│   │   ├── AuthGate.jsx             # Authentication gate and managed-login entry
│   │   ├── AuthGate.css             # Authentication screen styles
│   │   ├── NutritionResult.jsx      # Nutrition and analysis display
│   │   ├── App.css
│   │   ├── index.css
│   │   └── main.jsx                 # OIDC AuthProvider configuration
│   └── package.json
├── .gitignore
└── README.md
```

The tree highlights the primary application modules.

## Getting started

### Prerequisites

- Main backend: Python compatible with `requirements.txt`.
- Separate OCR environment: a Python version compatible with the specified PaddlePaddle and PaddleOCR releases. The Windows setup below uses Python 3.9; use a supported compatible Python version for production.
- Node.js and npm compatible with `frontend/package.json`
- Amazon Cognito user pool and public SPA app client configured for managed login, authorization code flow and email sign-in
- OpenAI API key
- USDA FoodData Central API key for USDA lookups
- Brave Search API key for website fallback
- Internet access for external APIs and permitted product pages

### 1. Clone

```powershell
git clone https://github.com/SumathiThanga/NutriLens-AI.git
cd NutriLens-AI
# If the latest implementation is on the feature branch:
git switch feature/parallel-nutrition-apis
```

### 2. Configure and start the backend

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Create `backend/.env` with the variable names expected by your installed backend:

```dotenv
OPENAI_API_KEY=your_openai_api_key
USDA_API_KEY=your_usda_api_key
BRAVE_SEARCH_API_KEY=your_brave_search_api_key
COGNITO_REGION=us-east-1
COGNITO_USER_POOL_ID=your_user_pool_id
COGNITO_CLIENT_ID=your_public_app_client_id
```

If your local code uses a different USDA environment-variable name, use that exact name instead. Ensure your application loads `.env` (for example, through `python-dotenv` or your shell environment).

For the updated catalog client, you can also configure an appropriate project contact address if supported:

```dotenv
OFF_CONTACT_EMAIL=your_project_contact@example.com
```

### 3. Configure the separate OCR environment (Windows)

From `backend/`, deactivate the main environment before creating the OCR environment:

```powershell
deactivate
py -3.9 -m venv .venv_ocr
.\.venv_ocr\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install paddlepaddle==3.3.0 -i https://www.paddlepaddle.org.cn/packages/stable/cpu/
python -m pip install paddleocr==3.3.0
deactivate
.\.venv\Scripts\Activate.ps1
```

Record the two OCR dependencies in `requirements_ocr.txt` if it is not already present. Initial OCR model downloads require network access. The main backend invokes the OCR CLI automatically using `.venv_ocr/Scripts/python.exe`; an alternative executable can be supplied through `NUTRILENS_OCR_PYTHON`. OCR is best-effort and is not required for name-based discovery.

Start the API from the main environment:

```powershell
uvicorn main:app --reload
```

- API: http://127.0.0.1:8000
- Swagger UI: http://127.0.0.1:8000/docs

### 4. Configure Cognito and start the frontend

Configure an Amazon Cognito user pool with email sign-in and self-registration. Create a public SPA app client without a client secret, enable authorization code grant and the `openid` and `email` scopes, and configure a Cognito managed-login domain. Register `http://localhost:5173/` as both an allowed callback URL and an allowed sign-out URL for local development.

Create `frontend/.env`:

```dotenv
VITE_COGNITO_AUTHORITY=https://cognito-idp.us-east-1.amazonaws.com/your_user_pool_id
VITE_COGNITO_CLIENT_ID=your_public_app_client_id
VITE_COGNITO_DOMAIN=https://your_domain_prefix.auth.us-east-1.amazoncognito.com
VITE_COGNITO_REDIRECT_URI=http://localhost:5173/
VITE_COGNITO_LOGOUT_URI=http://localhost:5173/
VITE_COGNITO_SCOPE="openid email"
```

Use the same user pool, region and app client in the frontend and backend. Replace placeholders with your own configuration. The backend validates public signing keys and does not require AWS access keys for JWT verification. Never place a client secret or backend API key in Vite environment variables, which are exposed to the browser.


In a second terminal, from the repository root:

```powershell
cd frontend
npm install
npm run dev
```

Open the URL printed by Vite (typically http://localhost:5173). The current local React integration uses `http://127.0.0.1:8000` as its API base URL.

## API endpoints

All seven functional endpoints below require a valid Cognito access token. The root endpoint and Swagger documentation remain public in the local implementation.

### Authenticate Swagger requests

1. Sign in to the React application and perform a product search.
2. In browser developer tools, open **Network**, select the request and inspect **Headers → Request Headers → Authorization**.
3. Copy the access token only (without `Bearer`). Open http://127.0.0.1:8000/docs and click **Authorize**. Replace any existing authorization with the token in the HTTPBearer value field.
4. Execute a protected endpoint. Swagger automatically adds the Bearer prefix. Obtain a fresh token when it expires; the current Swagger configuration does not refresh tokens automatically.

Treat access tokens as credentials. Do not share them, include them in screenshots or commit them to the repository.


| Method | Endpoint | Purpose |
| --- | --- | --- |
| `POST` | `/products/search` | Search catalog candidates with website fallback |
| `GET` | `/products/{barcode}` | Retrieve catalog details for a selected barcode |
| `GET` | `/nutrition/analyze/{barcode}` | Run exact-barcode retrieval, consolidation, and grounded AI analysis |
| `POST` | `/images/upload` | Classify an image, extract label information and run staged barcode discovery |
| `POST` | `/nutrition/analyze-web` | Analyze a confirmed server-discovered website candidate |
| `POST` | `/nutrition/ask` | Answer nutrition questions with optional product context |
| `POST` | `/chat/route` | Classify product search, nutrition question or out-of-scope intent |

### Search for a product

```http
POST /products/search
Authorization: Bearer <access_token>
Content-Type: application/json
```

```json
{
  "product_name": "Khatta Meetha Indian Mix"
}
```

Successful responses provide candidate products, typically with a barcode, name, brand, and thumbnail where available. **A search candidate is not a verified match.** Users must confirm the correct product.

### Retrieve a product by barcode

```http
GET /products/3017620422003
Authorization: Bearer <access_token>
```

The response includes catalog details and available nutrition fields. Missing values should remain missing.

### Analyze verified nutrition

```http
GET /nutrition/analyze/3017620422003
Authorization: Bearer <access_token>
```

The backend retrieves available exact-barcode records, verifies identity, normalizes nutrients, consolidates values with source information, builds a grounded LLM payload, and validates the structured AI response.

The structured analysis includes:

- `summary`
- `positive_aspects`
- `concerns`
- `recommendations`
- `limitations`

### Analyze a package image

Submit a JPEG, PNG, or WebP image to `POST /images/upload` as authenticated multipart form data (the existing upload flow has a 5 MB limit). The response may include `classification`, `product_info`, `nutrition_analysis`, `barcode_report`, and processing statuses.

Visible product details can include `product_name`, `brand`, `variant`, `barcode`, `identification_confidence`, `quantity`, `ingredients`, and `nutrition_facts`. A generated explanation based on incomplete image data **does not constitute verified nutrition analysis**.

### Analyze a website product

Search for a product such as `Omay Foods Potato Flakes Tangy Masala`. When the catalog returns no candidates, inspect `web_discovery.candidates` in the search response. Review the product identity, source URL and extracted facts before confirming a match.

```http
POST /nutrition/analyze-web
Authorization: Bearer <access_token>
Content-Type: application/json
```

```json
{
  "analysis_id": "copy_the_actual_candidate_analysis_id",
  "user_confirmed_identity": true
}
```

The backend resolves the opaque identifier from its temporary server-side candidate cache rather than accepting arbitrary nutrition facts from the browser. Identifiers expire after 30 minutes or earlier eviction/restart. Search again if a candidate expires.

| Analysis mode | Available evidence |
| --- | --- |
| `ingredient_based` | Reported ingredients without numerical nutrition |
| `nutrition_based` | Reported numerical nutrition without ingredients |
| `combined` | Both ingredients and numerical nutrition |
| `limited` | Other supported declarations only |

The response includes `verification_status`, `analysis_mode`, `source_url`, `status` and `analysis`. Analysis uses the same five structured fields as the barcode workflow. Website commentary is qualitative; numerical source values remain in the source table. Standard limitations are generated by the backend. If analysis fails, the frontend retains the extracted facts.

### Local authentication verification

| Scenario | Status |
| --- | --- |
| Email registration, login and logout | Passed |
| Missing access token | Passed — HTTP 401 |
| Invalid access token | Passed — HTTP 401 |
| Valid access token and authenticated product search/confirmation | Passed |
| Authenticated image upload and analysis | Passed |
| Authenticated nutrition Q&A | Passed |
| Expired access token | Validation implemented; runtime test pending |

These are local functional checks, not a production security audit.

## Processing behavior

### Barcode pipeline behavior

The pipeline stops at the first stage with checksum-valid candidates. It uses request-specific temporary directories, up to eight localization proposals, and OCR on the top two proposals (color and grayscale). The OCR subprocess has a 35-second timeout and a process-local concurrency guard. Lower-ranked crops may be missed, and OCR can be skipped when busy. A valid checksum does not establish product identity. Conflicting candidates and multiple-product images require caution; failed extraction preserves the existing vision/name-search workflow.

## Data quality, safety, and limitations

- **Exact identity first:** Similar product names, variants, or brands do not prove a match.
- **Incomplete catalogs:** Open Food Facts and USDA may not contain the requested exact barcode.
- **External API failures:** Open Food Facts can return HTTP 429/502/503 or time out. The UI must distinguish an unavailable service from a genuine no-results search.
- **Retries are bounded:** Fallback searches and caching improve usability but cannot fix a sustained upstream outage.
- **Per-100 g vs per-serving:** Do not compare or substitute nutrient values across serving bases without a valid conversion.
- **Unknown is not zero:** Missing nutrients must not be invented.
- **Evidence gaps:** Image-extracted ingredients and additives are not yet carried into the final catalog analysis when catalog ingredients are missing. Conflicting label readings, nutrient bases, and unsupported AI claims still require improved validation.
- **AI uncertainty:** Vision extraction and language-model analysis can be inaccurate; compare against the actual packaging when possible.
- **Not medical advice:** The app provides informational insights, not individualized dietary or medical recommendations.

### Website fallback limitations

Website extraction is best-effort and respects access failures rather than bypassing restrictions. Evidence matching and LLM validation reduce unsupported claims but cannot guarantee accuracy. Website sources are not merged into the exact-barcode nutrition pipeline as verified measurements.

### Production readiness

- Web caches and candidate identifiers are process-local; they are not shared across workers or bound to authenticated sessions.
- Network protections are defense-in-depth, not a complete production security audit. Additional egress controls, concurrency limits and abuse protection are needed.
- External websites may return rate limits, non-HTML content or incomplete information. Product ranking and identity validation may miss valid matches.
- Local Cognito authentication and JWT validation are implemented. Production authentication hardening, persistent multi-user storage, load testing and public HTTPS deployment remain pending.

## Security and configuration

Store API credentials in environment variables or a secrets manager. Never commit `.env` files, API keys, virtual environments or generated credentials. Apply least-privilege access and appropriate request limits before public deployment. Restrict CORS to trusted frontend origins, use HTTPS in production, and enforce customer ownership on stored resources and cached candidate identifiers. CORS is not an authentication mechanism.

## Future Enhancements

1. **Authentication enhancements:** Google sign-in, password-reset workflow verification, token renewal and expiration testing, role-based authorization and production security hardening.
2. **Customer-specific chat history:** DynamoDB-backed conversations, new chat, rename/delete, user profiles and strict cross-user authorization.
3. **Website barcode discovery:** Extract GTINs from manufacturer and retailer pages and validate against exact product identity and pack size.
4. **Evidence consolidation:** Retain image ingredients when catalog data is missing, reconcile conflicts, display INS additive names and functions, and improve allergen and nutrient validation.
5. **Nutrition features:** Portion calculator, product comparison and evidence-based marketing claim verification.
6. **AWS deployment:** Public HTTPS, secure configuration, shared caches and scalable infrastructure.
7. **Performance and reliability:** Concurrent request handling, load testing, monitoring and persistent OCR model loading.
8. **Data source expansion and multi-image support:** Additional trusted nutrition sources and multiple package views.

## License

No license has been specified. Add a `LICENSE` file if you want to grant reuse permissions.
