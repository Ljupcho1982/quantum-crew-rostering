using blazor_project.Components;
using blazor_project.Data;
using blazor_project.Data.Repositories.Customers;
using blazor_project.Data.Repositories.Interfaces;
using blazor_project.Models.Domain;
using blazor_project.Services;
using blazor_project.Services.Auth;
using blazor_project.Services.Customers;
using blazor_project.Services.Interfaces;
using blazor_project.Services.Rostering;
using blazor_project.Validators;
using Microsoft.AspNetCore.Components.Authorization;
using Microsoft.AspNetCore.HttpOverrides;
using Microsoft.AspNetCore.Identity;
using Microsoft.EntityFrameworkCore;

var builder = WebApplication.CreateBuilder(args);

// Connection string: prefer DATABASE_URL (Render's convention; postgres://user:pass@host:port/db)
// fall back to ConnectionStrings:DefaultConnection. We accept either an Npgsql
// connection string OR a SQLite one (recognized by "Data Source=" prefix);
// the latter is handy for zero-install dev.
var connectionString = BuildConnectionString(builder.Configuration);
var useSqlite = connectionString.TrimStart().StartsWith("Data Source=", StringComparison.OrdinalIgnoreCase);

builder.Services.AddDbContext<ApplicationDbContext>(options =>
{
    if (useSqlite)
    {
        options.UseSqlite(connectionString);
    }
    else
    {
        options.UseNpgsql(connectionString);
    }
});

// Identity
builder.Services.AddIdentity<ApplicationUser, IdentityRole>(opts =>
    {
        // In dev we skip email confirmation (SendGrid key is blank locally).
        // Production keeps it on via appsettings.json override if desired.
        opts.SignIn.RequireConfirmedEmail = !builder.Environment.IsDevelopment();
        opts.User.RequireUniqueEmail = true;
        opts.Password.RequiredLength = 6;
        opts.Password.RequireNonAlphanumeric = false;
        opts.Password.RequireDigit = false;
        opts.Password.RequireUppercase = false;
        opts.Password.RequireLowercase = false;
    })
    .AddEntityFrameworkStores<ApplicationDbContext>()
    .AddDefaultTokenProviders();

builder.Services.ConfigureApplicationCookie(opts =>
{
    opts.LoginPath = "/login";
    opts.LogoutPath = "/logout";
    opts.AccessDeniedPath = "/login";
    opts.ExpireTimeSpan = TimeSpan.FromHours(8);
    opts.SlidingExpiration = true;
});

builder.Services.AddAuthorization();

builder.Services.AddScoped<AuthenticationStateProvider, IdentityRevalidatingAuthenticationStateProvider>();
builder.Services.AddCascadingAuthenticationState();

builder.Services.Configure<SendGridOptions>(builder.Configuration.GetSection("SendGrid"));
builder.Services.AddScoped<IEmailSender<ApplicationUser>, SendGridEmailSender>();

builder.Services.AddScoped<ICustomerService, CustomerService>();
builder.Services.AddScoped<ICustomerRepository, CustomerRepository>();
builder.Services.AddScoped<INotificationService, NotificationService>();
builder.Services.AddScoped<CustomerValidator>();

// Quantum rostering: HttpClient -> Python microservice.
var quantumBaseUrl = builder.Configuration["QuantumService:BaseUrl"]
    ?? Environment.GetEnvironmentVariable("QUANTUM_SERVICE_URL")
    ?? "http://localhost:8001";
builder.Services.AddHttpClient<QuantumRosterClient>(c =>
{
    c.BaseAddress = new Uri(quantumBaseUrl);
    c.Timeout = TimeSpan.FromMinutes(10); // QAOA on real hardware can be slow
});
builder.Services.AddScoped<IQuantumRosterService, QuantumRosterService>();

builder.Services.AddRazorComponents()
    .AddInteractiveServerComponents();

builder.Services.AddHttpContextAccessor();
builder.Services.AddLogging();

// When hosted behind a reverse proxy (Render, etc.) honor the X-Forwarded-* headers
// so Request.IsHttps / RemoteIpAddress reflect the original client request.
builder.Services.Configure<ForwardedHeadersOptions>(opts =>
{
    opts.ForwardedHeaders = ForwardedHeaders.XForwardedFor | ForwardedHeaders.XForwardedProto;
    opts.KnownIPNetworks.Clear();
    opts.KnownProxies.Clear();
});

// Bind to $PORT (Render/Heroku/etc convention) if set; otherwise use the launch profile.
var port = Environment.GetEnvironmentVariable("PORT");
if (!string.IsNullOrEmpty(port))
{
    builder.WebHost.UseUrls($"http://0.0.0.0:{port}");
}

var app = builder.Build();

// Trust the reverse proxy's headers (must run before auth/redirect middleware).
app.UseForwardedHeaders();

// Ensure the database exists (dev convenience – use migrations for production).
using (var scope = app.Services.CreateScope())
{
    var db = scope.ServiceProvider.GetRequiredService<ApplicationDbContext>();
    db.Database.EnsureCreated();
}

if (!app.Environment.IsDevelopment())
{
    app.UseExceptionHandler("/Error", createScopeForErrors: true);
    app.UseHsts();
}

app.UseStatusCodePagesWithReExecute("/not-found", createScopeForStatusCodePages: true);

// Render terminates TLS at its edge proxy; the app itself only speaks HTTP.
if (app.Environment.IsDevelopment() && string.IsNullOrEmpty(port))
{
    app.UseHttpsRedirection();
}

app.UseAntiforgery();
app.UseAuthentication();
app.UseAuthorization();

app.MapStaticAssets();
app.MapRazorComponents<App>()
    .AddInteractiveServerRenderMode();

app.MapPost("/logout", async (HttpContext ctx, SignInManager<ApplicationUser> signInManager) =>
{
    await signInManager.SignOutAsync();
    return Results.Redirect("/login");
});

app.Run();

// ---

static string BuildConnectionString(IConfiguration config)
{
    var url = Environment.GetEnvironmentVariable("DATABASE_URL");
    if (!string.IsNullOrWhiteSpace(url))
    {
        // Convert postgres://user:pass@host:port/db (Render format)
        // → Npgsql key/value connection string with SSL enabled.
        var uri = new Uri(url);
        var userInfo = uri.UserInfo.Split(':', 2);
        var dbName = uri.AbsolutePath.TrimStart('/');
        return string.Join(';',
            $"Host={uri.Host}",
            $"Port={(uri.Port > 0 ? uri.Port : 5432)}",
            $"Database={dbName}",
            $"Username={Uri.UnescapeDataString(userInfo[0])}",
            $"Password={Uri.UnescapeDataString(userInfo.Length > 1 ? userInfo[1] : string.Empty)}",
            "SSL Mode=Require",
            "Trust Server Certificate=true");
    }

    return config.GetConnectionString("DefaultConnection")
        ?? throw new InvalidOperationException(
            "No database connection configured. Set DATABASE_URL or ConnectionStrings:DefaultConnection.");
}
