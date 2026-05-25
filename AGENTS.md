# AGENTS.md

> Conventions for AI agents (Claude Code, Copilot, Cursor, etc.) working in this repository.
> Read this **before** touching code. If a request conflicts with these rules, ask before deviating.

**Project**: `blazor_project` — .NET 10 Blazor Server app for **booking appointments with mechanics**.
**Domain in one line**: A customer browses mechanic availability, picks a slot, the mechanic gets an email to approve/decline, and the customer receives a confirmation email once approved.
**Backend stack**: Blazor Server · EF Core 10 · PostgreSQL (prod) / SQLite (dev) · ASP.NET Identity · FluentValidation · Mapster · SendGrid · OpenAI · QuestPDF
**Frontend stack**: **MudBlazor** (components) · **Tailwind CSS** (utility styling) · **Lucide** (icons) · **ApexCharts.Blazor** (data viz)
**Last reviewed**: 2026-05-25

### Roles

- **Customer** — books appointments, sees their booking history.
- **Mechanic** — publishes weekly availability, receives booking requests by email, approves/declines, sees their calendar.
- **ShopAdmin** *(optional, phase 2)* — manages mechanics inside a shop, sees all bookings.

### Core flow (the happy path)

```
Customer picks mechanic + slot
        │
        ▼
POST CreateAppointment ──► status = Pending ──► email to Mechanic
                                                 (Approve / Decline links, signed token)
                                                          │
                                          ┌───────────────┴───────────────┐
                                          ▼                               ▼
                                    Mechanic approves                Mechanic declines
                                          │                               │
                                          ▼                               ▼
                            status = Confirmed                   status = Declined
                            email to Customer                    email to Customer
                            (calendar .ics attached)             (suggest other slots)
```

---

## 1. Project Setup & AI Stack

### Local bootstrap

```powershell
# 1. Restore + build
dotnet restore
dotnet build

# 2. Database (dev defaults to SQLite — app.db is created on first run)
#    To use Postgres locally: set ConnectionStrings:DefaultConnection in appsettings.Development.json
dotnet ef database update

# 3. Tailwind watcher (rebuilds wwwroot/css/app.css on save)
npm install
npm run css:watch

# 4. Run the app (https://localhost:5001)
dotnet run
```

### Environment variables

| Variable | Purpose | Required |
|---|---|---|
| `DATABASE_URL` | Postgres URL (Render format: `postgres://user:pass@host:port/db`) | Prod |
| `ConnectionStrings__DefaultConnection` | Fallback EF connection string | Dev |
| `SendGrid__ApiKey` | Transactional email | Prod |
| `OPENAI_API_KEY` | OpenAI features (see §7) | Feature-gated |
| `PORT` | Bind port for reverse-proxy hosts | Render/Heroku |

Secrets live in `dotnet user-secrets` locally and in the host's environment in prod. **Never commit secrets** — `.env`, `appsettings.*.Production.json`, and `*.pfx` are gitignored. If you spot a leaked secret, stop and tell the user.

### AI agent stack

- **Claude Code** is the primary agent — this file is the source of truth for conventions.
- Skills used in this repo: `code-review`, `verify`, `security-review`, `run`.
- Slash commands worth knowing: `/review`, `/security-review`, `/init`.
- Memory: `C:\Users\ljupc\.claude\projects\C--blazor-project\memory\` — agents may write feedback/project memories there; user-specific preferences live in `MEMORY.md`.

### Frontend frameworks (locked-in choices)

We standardize on a single, opinionated frontend stack. **Do not introduce alternative component libraries** (Radzen, Syncfusion, FluentUI, Blazorise, Ant Design Blazor, Bootstrap) without a discussion — mixing libraries doubles the CSS surface and breaks design tokens.

| Concern | Pick | Why |
|---|---|---|
| Component library | **MudBlazor** (`MudBlazor` NuGet, latest stable) | Free, MIT, deep Blazor-Server support, themable, rich data grid, dialogs, snackbars, no JS interop friction. |
| Utility CSS | **Tailwind CSS v4** (via `tailwindcli` standalone, no Node required in CI) | Token-driven, purges unused classes, matches the dark Dribbble aesthetic in §4. |
| Icons | **Lucide** (via `Lucide.Blazor` or the static font CDN) | Consistent stroke style, large set, pairs cleanly with MudBlazor. |
| Charts | **ApexCharts.Blazor** (`Blazor-ApexCharts` NuGet) | Best-in-class interactive charts, dark theme native. |
| Forms & validation | MudBlazor inputs + **FluentValidation** via `Blazored.FluentValidation` | Server + client validation in one schema. |
| Notifications | **MudSnackbar** | Already in MudBlazor; no second toast library. |
| Modals / dialogs | **MudDialog** | Same reasoning. |
| Tables | **MudDataGrid** for rich (sortable/filterable/paged) lists; plain `<table>` with Tailwind for static reads. |
| Drag & drop | **MudBlazor's DropZone** components when needed. |
| Date picker | **MudDatePicker**. |
| Markdown render | **Markdig** (server-side) — render to HTML, sanitize, dump into `MarkupString`. No client-side markdown libs. |

#### MudBlazor wiring

```csharp
// Program.cs
builder.Services.AddMudServices(config =>
{
    config.SnackbarConfiguration.PositionClass = Defaults.Classes.Position.BottomRight;
    config.SnackbarConfiguration.VisibleStateDuration = 4000;
});
```

```razor
@* Components/App.razor — inside <head> *@
<link href="_content/MudBlazor/MudBlazor.min.css" rel="stylesheet" />
<link href="css/app.css" rel="stylesheet" />          @* Tailwind output *@

@* before </body> *@
<script src="_content/MudBlazor/MudBlazor.min.js"></script>
```

```razor
@* _Imports.razor *@
@using MudBlazor
```

```razor
@* Components/Layout/MainLayout.razor *@
<MudThemeProvider Theme="@Themes.Dark" IsDarkMode="true" />
<MudPopoverProvider />
<MudDialogProvider />
<MudSnackbarProvider />
```

#### Tailwind wiring

- `tailwind.config.js` at repo root, content globs cover `Components/**/*.razor` and `Features/**/*.razor`.
- Tokens from §4 mirror into `tailwind.config.js` `theme.extend.colors` so utilities (`bg-surface-card`, `text-brand-primary`) and MudBlazor variables agree.
- Build command: `npx @tailwindcss/cli -i ./wwwroot/css/app.input.css -o ./wwwroot/css/app.css --minify` (wired as an MSBuild `BeforeTargets="Build"` step in `blazor_project.csproj`).
- npm scripts: `css:watch` for dev, `css:build` for CI.

#### Frontend rules

- **Prefer a MudBlazor component over hand-rolled markup** when one exists. Don't reinvent dialogs, data grids, or autocompletes.
- **Use Tailwind utilities for layout & spacing** (`flex`, `grid`, `gap-*`, `p-*`, `rounded-*`); use MudBlazor for behavior (`MudButton`, `MudDialog`, `MudDataGrid`).
- **Never inline `style="..."` for anything reusable.** Add a Tailwind class or a CSS-isolated rule.
- **No Bootstrap.** Remove any lingering `bootstrap.css` references when you touch a page.
- **No jQuery.** Anything DOM-interactive goes through Blazor's `ElementReference` + minimal JS interop.
- **Component CSS isolation (`Foo.razor.css`)** is allowed for one-off tweaks; library-wide changes go in `wwwroot/css/app.input.css`.

---

## 2. Vertical Slice Architecture + CQRS + Custom Mediator

We use **vertical slices** (one folder per feature) over horizontal layers. Each slice owns its commands, queries, handlers, validators, DTOs, and Razor pages.

### Folder layout per feature

```
Features/
  Mechanics/                       # Mechanic profile + availability publishing
    Commands/
      UpdateMechanicProfile.cs
      SetWeeklyAvailability.cs
      BlockTimeSlot.cs             # vacation, sick day
    Queries/
      GetMechanicById.cs
      ListMechanics.cs             # search by service, city, rating
      GetMechanicAvailability.cs   # returns free slots for a date range
    Dto/
      MechanicDto.cs
      AvailabilitySlotDto.cs
    Pages/
      MechanicList.razor           # customer-facing browse
      MechanicDetail.razor         # profile + slot picker
      MyAvailability.razor         # mechanic-only — manage own schedule

  Appointments/                    # The booking flow
    Commands/
      CreateAppointment.cs         # customer books → status = Pending
      ApproveAppointment.cs        # mechanic confirms (signed token)
      DeclineAppointment.cs
      CancelAppointment.cs         # either party, with cutoff window
    Queries/
      GetAppointment.cs
      ListMyAppointments.cs        # customer or mechanic view (role-aware)
    Dto/
      AppointmentDto.cs
      AppointmentSummaryDto.cs
    Pages/
      BookingFlow.razor            # multi-step: service → slot → confirm
      MyAppointments.razor
      AppointmentDetail.razor
    Emails/
      ApprovalRequestEmail.cs      # mechanic notification template
      CustomerConfirmationEmail.cs
      CustomerDeclinedEmail.cs
    AppointmentTokens.cs           # signs/validates approve/decline links

  Services/                        # Service catalog (oil change, brakes, etc.)
    Queries/
      ListServices.cs
    Dto/
      ServiceDto.cs
```

> **Migration note**: the legacy `Services/Customers/`, `Data/Repositories/`, and `Components/Pages/Customers/` layout (from when the app was a customer-management demo) is being retired. Treat the `Customers` ASP.NET Identity table as **end-user accounts only** — customer profile data lives on `ApplicationUser`. New features MUST follow the slice layout above.

### Custom Mediator (no MediatR dependency)

We roll our own to keep the dependency surface small. Contract:

```csharp
public interface IRequest<TResponse> { }
public interface IRequestHandler<TRequest, TResponse> where TRequest : IRequest<TResponse>
{
    Task<TResponse> Handle(TRequest request, CancellationToken ct);
}

public interface IMediator
{
    Task<TResponse> Send<TResponse>(IRequest<TResponse> request, CancellationToken ct = default);
}
```

The default implementation resolves `IRequestHandler<TRequest, TResponse>` from the DI container. Handlers are auto-registered via assembly scan in `MediatorServiceCollectionExtensions.AddMediator()`.

### Rules

- **One handler per command/query.** Handlers depend on `ApplicationDbContext`, not repositories. The repository layer is being retired; do not add new `IXRepository` interfaces.
- **Commands return a result type** (`Result<T>` or `Result`), never throw for expected failures (validation, not-found, conflict). Throw only for genuinely exceptional state.
- **Queries are read-only.** Use `AsNoTracking()` and project to DTOs in the same EF query — never load entities and map after the fact.
- **Validators** live next to their command, use FluentValidation, and run inside the mediator pipeline (not in the Razor page).
- **Razor pages call `IMediator.Send(...)` directly.** No service classes in between.
- **Cancellation tokens** are mandatory on all handler methods.

### Example slice

```csharp
// Features/Appointments/Commands/CreateAppointment.cs
public record CreateAppointment(
    Guid MechanicId,
    int ServiceId,
    DateTime StartUtc,
    string CustomerNotes) : IRequest<Result<Guid>>;

public class CreateAppointmentValidator : AbstractValidator<CreateAppointment>
{
    public CreateAppointmentValidator()
    {
        RuleFor(x => x.MechanicId).NotEmpty();
        RuleFor(x => x.ServiceId).GreaterThan(0);
        RuleFor(x => x.StartUtc).GreaterThan(DateTime.UtcNow.AddMinutes(30))
            .WithMessage("Bookings need at least 30 minutes lead time.");
        RuleFor(x => x.CustomerNotes).MaximumLength(1000);
    }
}

public class CreateAppointmentHandler(
    ApplicationDbContext db,
    ICurrentUser user,
    IAppointmentTokenService tokens,
    IEmailSender email,
    ILogger<CreateAppointmentHandler> log)
    : IRequestHandler<CreateAppointment, Result<Guid>>
{
    public async Task<Result<Guid>> Handle(CreateAppointment cmd, CancellationToken ct)
    {
        var mechanic = await db.Mechanics
            .Include(m => m.Availability)
            .FirstOrDefaultAsync(m => m.Id == cmd.MechanicId, ct);
        if (mechanic is null) return Result<Guid>.NotFound("Mechanic not found.");

        var service = await db.Services.FindAsync([cmd.ServiceId], ct);
        if (service is null) return Result<Guid>.NotFound("Service not found.");

        var endUtc = cmd.StartUtc.Add(service.Duration);

        // Slot must fall inside published availability AND not collide with another booking.
        if (!mechanic.IsAvailable(cmd.StartUtc, endUtc))
            return Result<Guid>.Conflict("That slot is no longer available.");

        var clash = await db.Appointments.AnyAsync(a =>
            a.MechanicId == cmd.MechanicId &&
            a.Status != AppointmentStatus.Declined &&
            a.Status != AppointmentStatus.Cancelled &&
            a.StartUtc < endUtc && cmd.StartUtc < a.EndUtc, ct);
        if (clash) return Result<Guid>.Conflict("That slot is no longer available.");

        var appointment = new Appointment
        {
            Id = Guid.NewGuid(),
            CustomerId = user.Id,
            MechanicId = cmd.MechanicId,
            ServiceId = cmd.ServiceId,
            StartUtc = cmd.StartUtc,
            EndUtc = endUtc,
            Status = AppointmentStatus.Pending,
            CustomerNotes = cmd.CustomerNotes,
        };
        db.Appointments.Add(appointment);
        await db.SaveChangesAsync(ct);

        await email.SendApprovalRequestAsync(mechanic, appointment, tokens.Issue(appointment.Id), ct);
        log.LogInformation("Appointment {Id} pending for mechanic {MechanicId}", appointment.Id, mechanic.Id);
        return Result<Guid>.Ok(appointment.Id);
    }
}
```

---

## 3. Convention Rules (lock these in)

### Naming & style

- **C# 13 / .NET 10**, nullable enabled, `ImplicitUsings` on.
- File-scoped namespaces. Primary constructors where they reduce noise.
- `PascalCase` for types/methods/properties, `_camelCase` for private fields, `camelCase` for locals/params.
- Async methods end in `Async` **except** mediator handler `Handle` (by convention).
- One public type per file. Records for DTOs, commands, queries. Classes for entities and handlers.

### Blazor

- **Server interactivity only** (`@rendermode InteractiveServer`). Do not introduce WASM without discussion.
- Code-behind (`.razor.cs`) for anything beyond ~30 lines of `@code`.
- CSS isolation (`Component.razor.css`) over global styles. Global styles live in `wwwroot/css/app.css`.
- No `@inject HttpClient` inside components — call `IMediator` instead.

### Data access

- EF Core only. No Dapper, no raw ADO.
- Migrations are checked in. Run `dotnet ef migrations add <Name>` from the project root.
- **Soft delete** via `IsDeleted` + global query filter. Hard delete is opt-in per use case.
- Every entity has `CreatedUtc`, `UpdatedUtc`, `CreatedBy`, `UpdatedBy` (audit fields populated by `SaveChangesAsync` interceptor — to be added; for now set manually in handlers).

### Errors & logging

- Return `Result<T>` from handlers; let pages map the failure to a UI message.
- Use `ILogger<T>` with structured templates: `_logger.LogWarning("Appointment {Id} not found", id);` — never string concatenation.
- Never log secrets, tokens, or full request bodies.

### Tests

- xUnit + FluentAssertions (to be added). Tests live in `tests/blazor_project.Tests/` mirroring the feature folder layout.
- **Integration tests hit a real Postgres** (testcontainers) — do not mock `DbContext`. Reason: the prior incident with mocked tests masking a broken migration.
- Component tests use `bUnit`.

### Don't do this

- Don't add new `IXRepository` abstractions — handlers talk to `DbContext`.
- Don't introduce MediatR, AutoMapper, or a generic DI framework on top of the built-in container.
- Don't add `--no-verify` to git commits or skip hooks.
- Don't create planning, decision, or analysis docs unless asked. Work from conversation context.
- Don't write multi-paragraph comments — one short `// why` line if the reason isn't obvious.

---

## 4. UI Restyle — Dribbble Reference

Source design: <https://dribbble.com/shots/24267299-App-Store-Screenshots>

### Tokens (CSS custom properties → `wwwroot/css/app.css`)

```css
:root {
  --brand-primary: #6C5CE7;       /* indigo accent from the shot */
  --brand-secondary: #00D4B1;     /* mint highlight */
  --surface-bg: #0F1115;          /* near-black canvas */
  --surface-card: #1A1D24;        /* elevated panel */
  --surface-muted: #242832;
  --text-primary: #FFFFFF;
  --text-secondary: #B4B8C5;
  --text-muted: #7A7F8E;
  --radius-sm: 8px;
  --radius-md: 14px;
  --radius-lg: 22px;
  --shadow-card: 0 8px 24px rgba(0, 0, 0, 0.35);
  --font-display: "Inter", system-ui, sans-serif;
}
```

### Component checklist

- **Cards**: `border-radius: var(--radius-lg)`, soft shadow, no borders.
- **Buttons**: pill-shaped primary in `--brand-primary`; ghost buttons with `--text-secondary` outline.
- **Navigation**: dark sidebar with icon + label rows, active state pill.
- **Data tables**: zebra-free, generous row height (`56px`), sticky header.
- **Forms**: floating labels, focused state uses `--brand-primary` ring.
- **Iconography**: Lucide icon set (`<link rel="stylesheet" href="https://unpkg.com/lucide-static/font/lucide.css">`).

### Restyle workflow for agents

1. Capture the screenshot reference into `docs/design/dribbble-24267299.png` (download once; don't re-fetch on every run).
2. Update tokens in `wwwroot/css/app.css`.
3. Restyle shared layout first: `MainLayout.razor`, `NavMenu.razor`.
4. Page-by-page sweep — Mechanic browse → Booking flow → My appointments → Mechanic's calendar → Auth.
5. Verify each page in browser with the `verify` skill before moving on. Do **not** claim "restyled" without visual confirmation.

---

## 5. Azure Deploy + Continuous Deployment

> Current prod is on **Render** (see [DEPLOY.md](DEPLOY.md)). The Azure path below is the target migration.

### Target topology

- **Azure App Service** (Linux, .NET 10 stack) for the Blazor app.
- **Azure Database for PostgreSQL Flexible Server** (Burstable B1ms in non-prod).
- **Azure Key Vault** for `OPENAI_API_KEY`, `SendGrid__ApiKey`, Postgres password.
- **Application Insights** for telemetry.

### One-time provisioning (Bicep)

Provisioning lives in `infra/main.bicep`. Deploy with:

```powershell
az deployment sub create `
  --location westeurope `
  --template-file infra/main.bicep `
  --parameters environmentName=prod
```

### Continuous deployment (GitHub Actions)

File: `.github/workflows/azure-deploy.yml`

- Trigger: push to `main`.
- Steps: `dotnet test` → `dotnet publish -c Release` → `azure/webapps-deploy@v3` with OIDC federated credentials (no client secret).
- Database migrations run via `dotnet ef database update` as a **separate job** before the app deploy, gated on success.

### Production checklist

- [ ] App Service Always On = true
- [ ] `WEBSITES_PORT` = the value the app binds to via `PORT`
- [ ] HTTPS Only = true, min TLS = 1.2
- [ ] Diagnostic logs → Log Analytics workspace
- [ ] Managed Identity granted `Key Vault Secrets User`
- [ ] App settings reference Key Vault via `@Microsoft.KeyVault(...)` syntax
- [ ] Health check path = `/health` (endpoint to be added)

### Agent guardrails for deploys

- **Never run `az` commands that mutate prod resources without explicit user approval.** Provisioning, deploying, scaling, deleting — all confirm first.
- Workflow YAML edits are fine; triggering a deploy is a user action.

---

## 6. Appointment Booking Flow (the core feature)

This is the heart of the app. Treat the flow below as a hard contract — any deviation needs discussion.

### Domain model

```csharp
public class Mechanic
{
    public Guid Id { get; set; }
    public string UserId { get; set; } = "";        // FK → ApplicationUser
    public string DisplayName { get; set; } = "";
    public string Bio { get; set; } = "";
    public string City { get; set; } = "";
    public string TimeZoneId { get; set; } = "UTC"; // IANA, e.g. "Europe/Skopje"
    public List<ServiceOffering> Services { get; set; } = [];
    public List<AvailabilityRule> Availability { get; set; } = []; // recurring weekly
    public List<TimeBlock> Blocks { get; set; } = [];              // vacations/sick days
    public List<Appointment> Appointments { get; set; } = [];
}

public class AvailabilityRule
{
    public Guid Id { get; set; }
    public Guid MechanicId { get; set; }
    public DayOfWeek DayOfWeek { get; set; }
    public TimeOnly StartLocal { get; set; }
    public TimeOnly EndLocal { get; set; }
}

public class Appointment
{
    public Guid Id { get; set; }
    public string CustomerId { get; set; } = "";    // FK → ApplicationUser
    public Guid MechanicId { get; set; }
    public int ServiceId { get; set; }
    public DateTime StartUtc { get; set; }
    public DateTime EndUtc { get; set; }
    public AppointmentStatus Status { get; set; }   // Pending|Confirmed|Declined|Cancelled|Completed
    public string CustomerNotes { get; set; } = "";
    public string? MechanicNotes { get; set; }
    public DateTime CreatedUtc { get; set; }
    public DateTime? DecidedUtc { get; set; }       // when mechanic approved/declined
}
```

### Availability calculation

- Available slots = `AvailabilityRule` time windows for the requested date(s), **converted to UTC using the mechanic's TimeZoneId**, minus existing Pending/Confirmed appointments, minus `TimeBlock`s.
- Slot granularity = service duration (rounded up to the nearest 15 min). A 1-hour service shown on a 9:00–12:00 window yields slots `09:00, 09:15, 09:30 … 11:00`.
- The `GetMechanicAvailability` query returns slots for a date range (max 14 days) — never the entire calendar.

### Email approval workflow

1. `CreateAppointment` sets status = `Pending` and sends an email to the mechanic.
2. The email contains **two signed, single-use, time-limited URLs**:
   - `https://app/appointments/{id}/approve?t={token}`
   - `https://app/appointments/{id}/decline?t={token}`
3. Tokens are issued by `IAppointmentTokenService` using `IDataProtector` (`"AppointmentTokens.v1"` purpose string). Payload = `{appointmentId, action, expUtc}`. TTL = 7 days. **Single-use** — record `DecidedUtc` and reject further uses.
4. The approve/decline endpoints are `[AllowAnonymous]` minimal API routes (mechanic may not be logged in when clicking from email). The token IS the auth.
5. On approve → status = `Confirmed`, send customer confirmation email with `.ics` calendar attachment. On decline → status = `Declined`, send customer "try another slot" email with a deep link back to the mechanic's profile.

### Email templates

Stored as Razor components (`RazorComponentEmailRenderer`) in `Features/Appointments/Emails/`. Each one is server-rendered to HTML with tokens substituted.

| Template | Trigger | To | Subject |
|---|---|---|---|
| `ApprovalRequestEmail.razor` | `CreateAppointment` | Mechanic | `New booking request — {ServiceName} on {LocalDate}` |
| `CustomerConfirmationEmail.razor` | `ApproveAppointment` | Customer | `Your appointment is confirmed for {LocalDateTime}` |
| `CustomerDeclinedEmail.razor` | `DeclineAppointment` | Customer | `{MechanicName} can't make {LocalDateTime} — pick another slot` |
| `AppointmentReminderEmail.razor` | Background job, 24 h before `StartUtc` | Both | `Reminder: appointment tomorrow at {LocalTime}` |
| `AppointmentCancelledEmail.razor` | `CancelAppointment` | Other party | `Appointment on {LocalDateTime} cancelled` |

Implementation rules:
- All emails go through `IEmailSender` → `SendGridEmailSender` (already wired). Do not bypass it.
- Render Razor → HTML via `HtmlRenderer.RenderComponentAsync<T>(parameters)`.
- Include a plaintext fallback (SendGrid supports both).
- The customer's confirmation email attaches an `.ics` file — generate with `Ical.Net` (add the package; do not hand-write iCalendar strings).
- All times in the email body are rendered in the **recipient's local time zone** (mechanic's for mechanic emails, customer's stored preference for customer emails — default `Europe/Skopje`).

### Concurrency / double-booking

- Two customers may pick the same slot simultaneously. Guard with:
  1. A unique partial index on `Appointments(MechanicId, StartUtc) WHERE Status IN ('Pending','Confirmed')`.
  2. Wrap the clash check + insert in a serializable transaction, OR catch the `DbUpdateException` from the unique index and return `Conflict`.
- The page surfaces the conflict with "That slot was just taken — here are the next 3 free slots."

### Cancellation rules

- Customer can cancel up to **2 hours** before `StartUtc` without penalty (configurable per mechanic in phase 2).
- Mechanic can cancel any time but cancelling within 24 h triggers an apology email and offers two alternate slots.
- Cancelled rows are kept (history, audit, no-show tracking) — never hard-deleted.

### Reminders

- Hosted background service (`AppointmentReminderService : BackgroundService`) runs every 5 minutes, finds `Confirmed` appointments where `StartUtc - 24h` ∈ (last run, now), sends reminders, marks `ReminderSentUtc`. Idempotent on `ReminderSentUtc IS NULL`.

### Authorization

- `[Authorize(Roles = "Customer")]` for booking pages.
- `[Authorize(Roles = "Mechanic")]` for availability management and the in-app calendar.
- The approve/decline endpoints are token-authenticated (see above) — `[AllowAnonymous]` on the route, manual validation in the handler.
- Every appointment handler verifies the current user is either the customer on the appointment OR the mechanic — checked **inside the handler**, not the page.

---

## 7. OpenAI Service-Triage Feature

### Scope

When a customer starts a booking they're often unsure which service they need ("car makes a weird noise when I brake"). The triage feature takes their free-text description and returns:

- A ranked list of likely services from our catalog (e.g. `BrakePadReplacement`, `BrakeFluidFlush`, `RotorInspection`).
- An estimated duration range.
- A "things to mention to the mechanic" checklist.
- A confidence score per suggestion.

The customer reviews the suggestions, picks one (or "I'm not sure, let the mechanic decide"), then proceeds to the slot picker.

### Stack

- **Client**: official `OpenAI` NuGet package (`OpenAI` v2.x).
- **Model default**: `gpt-4o-mini` (cheap, fast, sufficient for triage).
- **Structured output**: JSON schema mode — no free-text parsing.
- **No streaming for triage** — the response is small and we want to validate the whole JSON before showing it.

### Slice layout

```
Features/Triage/
  Commands/
    TriageRequest.cs               # IRequest<Result<TriageResult>>
  Dto/
    TriageResult.cs                # ranked suggestions + duration + tips
    TriageSuggestion.cs
  Pages/
    TriageStep.razor               # used inside BookingFlow.razor as step 1
  Prompts/
    triage-system.md               # versioned system prompt, reviewed in PRs
  OpenAiTriageService.cs           # thin wrapper around OpenAI client
```

### Configuration

```jsonc
// appsettings.json
"OpenAi": {
  "ApiKey": "",                 // set via env or Key Vault
  "Model": "gpt-4o-mini",
  "MaxOutputTokens": 600,
  "Temperature": 0.2          // low — we want deterministic catalog mapping
}
```

### Conventions

- **Never log prompts or completions verbatim** — log token counts and latency only. Customer descriptions may contain PII (license plate, address).
- **Cost guardrail**: per-user daily limit (default 20 triage calls) tracked in `TriageUsage` table. Enforced in `TriageRequestHandler`.
- **Prompt changes go through review.** Edits to `Prompts/triage-system.md` require a PR with rationale; do not "tweak the system prompt" inline.
- **Schema enforcement**: define a `TriageResult` record and pass its JSON schema to OpenAI's `response_format`. Service IDs returned by the model are validated against the live `Services` table — drop any unknown IDs silently and log a warning.
- **Catalog freshness**: the system prompt is built at handler time from the current `Services` table so the model can only suggest services we actually offer.
- **Disclaimer required**: every triage response shown to the user is wrapped with "This is an AI suggestion, not a diagnosis. The mechanic will confirm during the appointment."
- **Timeouts**: 30s per request, with retry on `429` using exponential backoff (max 3 attempts).
- **Triage is optional** — never block the booking flow if OpenAI is down. Surface a "skip triage, let the mechanic decide" link.

### Minimum viable handler skeleton

```csharp
public record TriageRequest(string CustomerDescription, string? VehicleMakeModel) : IRequest<Result<TriageResult>>;

public class TriageRequestHandler(
    OpenAIClient client,
    IOptions<OpenAiOptions> options,
    ICurrentUser user,
    ApplicationDbContext db,
    ILogger<TriageRequestHandler> log) : IRequestHandler<TriageRequest, Result<TriageResult>>
{
    public async Task<Result<TriageResult>> Handle(TriageRequest cmd, CancellationToken ct)
    {
        if (await ExceededDailyQuota(user.Id, ct))
            return Result<TriageResult>.Fail("Daily triage limit reached. Pick a service manually or skip triage.");

        var catalog = await db.Services.AsNoTracking()
            .Select(s => new { s.Id, s.Name, s.Description, s.DefaultDuration })
            .ToListAsync(ct);

        var sw = Stopwatch.StartNew();
        // ... call OpenAI with structured output, system prompt built from catalog ...
        // ... validate every suggested ServiceId is in `catalog` ...
        log.LogInformation("Triage completed in {Ms}ms, {Tokens} tokens", sw.ElapsedMilliseconds, usage.TotalTokens);
        return Result<TriageResult>.Ok(triage);
    }
}
```

---

## 8. Mechanic Reports (PDF + Printable)

### Scope

A mechanic picks a **single date or a date range** (max 12 months) and gets either:
- a downloadable **PDF** report, or
- a **print-friendly** browser view (auto-opens the print dialog), or
- a **CSV** export (same columns as PDF, for spreadsheets).

The report covers their appointments in that period: list, status counts, total booked hours, no-shows, and a small per-day chart.

### Stack

- **PDF generation**: **QuestPDF** (`QuestPDF` NuGet) — fluent C# document API, no headless browser required, no HTML→PDF round-trip.
  - License: **Community** (free for organizations <$1M USD annual revenue). Set `QuestPDF.Settings.License = LicenseType.Community;` once in `Program.cs`. If revenue grows past the threshold, switch to a paid license **before** shipping; do not silently keep using Community.
- **CSV**: hand-rolled writer in `Features/Reports/MechanicReportCsv.cs` (no CsvHelper — the schema is fixed and tiny).
- **Print view**: a Razor page with a print stylesheet + a JS-interop call to `window.print()`.

> Do NOT introduce iText, PuppeteerSharp, wkhtmltopdf, DinkToPdf, or Syncfusion PDF. One PDF library only.

### Slice layout

```
Features/Reports/
  Commands/
    GenerateMechanicReport.cs        # IRequest<Result<ReportFile>>
  Queries/
    GetMechanicReportData.cs         # data assembly only (DTOs, no rendering)
  Dto/
    MechanicReportRequest.cs
    MechanicReportData.cs            # what the renderers consume
    AppointmentLineDto.cs
    ReportSummaryDto.cs              # totals + counts
  Documents/
    MechanicReportDocument.cs        # QuestPDF IDocument
  Pages/
    Reports.razor                    # date pickers + Download PDF / Print / Export CSV
    PrintableMechanicReport.razor    # @page, print-styled, auto-prints
  MechanicReportCsv.cs               # CSV writer
  ReportsEndpoints.cs                # minimal API: GET /reports/mechanic/{id}.pdf
```

### Report contents

| Section | Fields |
|---|---|
| Header | Shop logo (phase 2), mechanic display name, report period (`From – To`, mechanic local TZ), generated-at timestamp |
| Summary band | Total appointments · Confirmed · Declined · Cancelled · Completed · No-show · Total booked hours |
| Daily chart | Bar chart, appointments per day (rendered as SVG via QuestPDF's native drawing — no JS chart) |
| Appointments table | Date · Local time · Customer (first name + last initial) · Service · Duration · Status · Customer notes (truncated) |
| Footer | Page `n` of `m` · "Generated by AutoMechanic Bookings" · disclaimer |

### Rules

- **Date range** is `[From, To]` inclusive, `DateOnly` (mechanic local). Single-date selection = `From == To`.
- **Range cap**: 12 months. Validator rejects anything wider.
- **Time zone**: dates interpreted in the mechanic's `TimeZoneId`, converted to UTC for the query, then rendered back in local TZ in the output.
- **Reports are generated on demand and not stored.** Always regenerate from source data — no "cached PDF" table. (If perf becomes an issue, add a short-lived in-memory cache keyed on `mechanicId + from + to + format`; do not persist.)
- **Pagination**: PDFs with >50 appointment rows paginate at 50 rows/page. Summary band repeats on every page.
- **PII minimization**: PDFs include customer **first name + last initial only**. No email, no phone, no full address. (CSV follows the same rule — if the mechanic needs full contact info they open the appointment in-app where access is logged.)
- **Authorization**: only the mechanic whose ID is in the request can generate their own report. ShopAdmin (phase 2) can generate for any mechanic in their shop. Verified **inside the handler**.
- **File naming**: `mechanic-report-{slug(DisplayName)}-{From:yyyy-MM-dd}-{To:yyyy-MM-dd}.{pdf|csv}`. Returned via `Content-Disposition: attachment`.
- **Streaming download** for large reports (>2 MB): write directly to the response `Stream` from the minimal-API endpoint; don't buffer the full byte array in memory.

### Configuration

```csharp
// Program.cs — once, at startup
QuestPDF.Settings.License = QuestPDF.Infrastructure.LicenseType.Community;
QuestPDF.Settings.EnableDebugging = builder.Environment.IsDevelopment();
```

### Minimum viable handler skeleton

```csharp
public record GenerateMechanicReport(
    Guid MechanicId,
    DateOnly From,
    DateOnly To,
    ReportFormat Format) : IRequest<Result<ReportFile>>;

public enum ReportFormat { Pdf, Csv }

public record ReportFile(byte[] Bytes, string FileName, string ContentType);

public class GenerateMechanicReportValidator : AbstractValidator<GenerateMechanicReport>
{
    public GenerateMechanicReportValidator()
    {
        RuleFor(x => x.MechanicId).NotEmpty();
        RuleFor(x => x.From).LessThanOrEqualTo(x => x.To)
            .WithMessage("From date must be on or before To date.");
        RuleFor(x => x).Must(x => x.To.DayNumber - x.From.DayNumber <= 366)
            .WithMessage("Report range cannot exceed 12 months.");
    }
}

public class GenerateMechanicReportHandler(
    ApplicationDbContext db,
    ICurrentUser user,
    ILogger<GenerateMechanicReportHandler> log)
    : IRequestHandler<GenerateMechanicReport, Result<ReportFile>>
{
    public async Task<Result<ReportFile>> Handle(GenerateMechanicReport cmd, CancellationToken ct)
    {
        var mechanic = await db.Mechanics.AsNoTracking()
            .FirstOrDefaultAsync(m => m.Id == cmd.MechanicId, ct);
        if (mechanic is null) return Result<ReportFile>.NotFound("Mechanic not found.");
        if (mechanic.UserId != user.Id) return Result<ReportFile>.Forbidden();

        var tz = TimeZoneInfo.FindSystemTimeZoneById(mechanic.TimeZoneId);
        var fromUtc = TimeZoneInfo.ConvertTimeToUtc(cmd.From.ToDateTime(TimeOnly.MinValue), tz);
        var toUtc   = TimeZoneInfo.ConvertTimeToUtc(cmd.To.ToDateTime(TimeOnly.MaxValue),   tz);

        var rows = await db.Appointments.AsNoTracking()
            .Where(a => a.MechanicId == cmd.MechanicId && a.StartUtc >= fromUtc && a.StartUtc <= toUtc)
            .OrderBy(a => a.StartUtc)
            .Select(a => new AppointmentLineDto(/* projection */))
            .ToListAsync(ct);

        var data = new MechanicReportData(mechanic, cmd.From, cmd.To, rows, ReportSummaryDto.From(rows));

        var (bytes, contentType, ext) = cmd.Format switch
        {
            ReportFormat.Pdf => (new MechanicReportDocument(data).GeneratePdf(), "application/pdf", "pdf"),
            ReportFormat.Csv => (MechanicReportCsv.Render(data),                  "text/csv",        "csv"),
            _ => throw new InvalidOperationException($"Unsupported format {cmd.Format}")
        };

        var fileName = $"mechanic-report-{Slug(mechanic.DisplayName)}-{cmd.From:yyyy-MM-dd}-{cmd.To:yyyy-MM-dd}.{ext}";
        log.LogInformation("Report generated for {MechanicId}, {Days} days, {Format}, {Bytes} bytes",
            cmd.MechanicId, cmd.To.DayNumber - cmd.From.DayNumber + 1, cmd.Format, bytes.Length);
        return Result<ReportFile>.Ok(new ReportFile(bytes, fileName, contentType));
    }
}
```

### Minimal API endpoint (download)

```csharp
// ReportsEndpoints.cs
app.MapGet("/reports/mechanic/{mechanicId:guid}.{ext}", async (
    Guid mechanicId, string ext, DateOnly from, DateOnly to,
    IMediator mediator, HttpContext http, CancellationToken ct) =>
{
    var format = ext.Equals("csv", StringComparison.OrdinalIgnoreCase) ? ReportFormat.Csv : ReportFormat.Pdf;
    var result = await mediator.Send(new GenerateMechanicReport(mechanicId, from, to, format), ct);
    return result.IsSuccess
        ? Results.File(result.Value.Bytes, result.Value.ContentType, result.Value.FileName)
        : result.ToHttpResult();
}).RequireAuthorization(p => p.RequireRole("Mechanic"));
```

### Printable Razor page

```razor
@* Features/Reports/Pages/PrintableMechanicReport.razor *@
@page "/reports/mechanic/{MechanicId:guid}/print"
@attribute [Authorize(Roles = "Mechanic")]
@inject IMediator Mediator
@inject IJSRuntime JS

<div class="print-area">
    @* ... same data as PDF, semantic HTML, no MudBlazor chrome ... *@
</div>

@code {
    [Parameter] public Guid MechanicId { get; set; }
    [SupplyParameterFromQuery] public DateOnly From { get; set; }
    [SupplyParameterFromQuery] public DateOnly To { get; set; }

    protected override async Task OnAfterRenderAsync(bool firstRender)
    {
        if (firstRender) await JS.InvokeVoidAsync("window.print");
    }
}
```

```css
/* wwwroot/css/print.css — loaded only via <link media="print"> */
@media print {
    nav, aside, .mud-appbar, .no-print { display: none !important; }
    body { background: white; color: black; }
    .print-area { padding: 0; }
    .page-break { page-break-after: always; }
    a[href]::after { content: ""; }            /* don't print URLs after links */
}
```

### Frontend (Reports.razor)

- `MudDateRangePicker` for the period (default = current month).
- Three actions side-by-side: **Download PDF** (hits the minimal-API endpoint via `<a href>` with `download` attribute), **Print** (opens `PrintableMechanicReport` in a new tab), **Export CSV**.
- Disable buttons + show `MudProgressLinear` while a request is in flight.
- After download, snackbar: "Report ready — check your downloads."

### Phase-2 hooks

- **Monthly auto-email**: a `MonthlyReportService : BackgroundService` runs on the 1st of each month, generates the previous month's PDF for each mechanic, emails it via `IEmailSender`. Uses the same `GenerateMechanicReport` command — no parallel renderer.
- **Shared link**: signed, time-limited URLs (same `IDataProtector` pattern as approval tokens) so mechanics can forward a read-only report link to their accountant.

---

## 9. Agent Workflow Checklist

Before you finish a task, confirm:

- [ ] Feature lives in a vertical slice (or extends the existing legacy slice intentionally).
- [ ] No new repository abstractions introduced.
- [ ] Handlers use `CancellationToken`.
- [ ] DTOs are records; entities are classes.
- [ ] Validators co-located with commands.
- [ ] No secrets in code, config, or commit messages.
- [ ] UI changes verified in a browser (use the `verify` skill).
- [ ] `dotnet build` is clean — no new warnings.
- [ ] If you touched prompts, the prompt file is updated and the diff is reviewed.
- [ ] If you touched the booking flow, the double-booking guard (unique index + transaction) is still in place.
- [ ] If you added or changed an email, both HTML and plaintext versions render and links resolve in the recipient's time zone.
- [ ] If you touched the reports feature, PII rules (first name + last initial) and the 12-month range cap are still enforced.
- [ ] If you touched deploy config or Azure resources, you asked the user before applying.

---

## 10. Related Docs

- [agent.md](agent.md) — legacy architecture doc (predecessor to this file; superseded for new work)
- [DEPLOY.md](DEPLOY.md) — current Render deployment
- [IMPLEMENTATION_SUMMARY.md](IMPLEMENTATION_SUMMARY.md) — feature implementation notes
- [ui.md](ui.md) — UI/UX notes
- [vertical-skill.md](vertical-skill.md) — vertical slice rationale
