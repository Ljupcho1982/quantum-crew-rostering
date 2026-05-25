using Microsoft.AspNetCore.Identity.EntityFrameworkCore;
using Microsoft.EntityFrameworkCore;
using blazor_project.Models.Domain;

namespace blazor_project.Data;

/// <summary>
/// Entity Framework Core database context for the application.
/// </summary>
public class ApplicationDbContext : IdentityDbContext<ApplicationUser>
{
    public ApplicationDbContext(DbContextOptions<ApplicationDbContext> options)
        : base(options)
    {
    }

    public DbSet<Customer> Customers => Set<Customer>();
    public DbSet<Flight> Flights => Set<Flight>();
    public DbSet<CrewMember> CrewMembers => Set<CrewMember>();
    public DbSet<RosterRun> RosterRuns => Set<RosterRun>();
    public DbSet<RosterAssignment> RosterAssignments => Set<RosterAssignment>();

    protected override void OnModelCreating(ModelBuilder modelBuilder)
    {
        base.OnModelCreating(modelBuilder);

        modelBuilder.Entity<Flight>(entity =>
        {
            entity.HasKey(e => e.FlightId);
            entity.Property(e => e.FlightNumber).IsRequired().HasMaxLength(10);
            entity.Property(e => e.Origin).IsRequired().HasMaxLength(8);
            entity.Property(e => e.Destination).IsRequired().HasMaxLength(8);
            entity.Property(e => e.AircraftType).HasMaxLength(20);
            entity.Property(e => e.BaseCost).HasPrecision(12, 2);
            entity.HasIndex(e => e.FlightNumber);
            entity.HasIndex(e => e.DepartureUtc);
        });

        modelBuilder.Entity<CrewMember>(entity =>
        {
            entity.HasKey(e => e.CrewMemberId);
            entity.Property(e => e.EmployeeCode).IsRequired().HasMaxLength(20);
            entity.Property(e => e.FirstName).IsRequired().HasMaxLength(100);
            entity.Property(e => e.LastName).IsRequired().HasMaxLength(100);
            entity.Property(e => e.Role).IsRequired().HasMaxLength(30);
            entity.Property(e => e.HomeBase).HasMaxLength(8);
            entity.Property(e => e.HourlyRate).HasPrecision(10, 2);
            entity.Property(e => e.OvertimeMultiplier).HasPrecision(4, 2);
            entity.HasIndex(e => e.EmployeeCode).IsUnique();
            entity.HasIndex(e => e.Role);
        });

        modelBuilder.Entity<RosterRun>(entity =>
        {
            entity.HasKey(e => e.RosterRunId);
            entity.Property(e => e.Status).IsRequired().HasMaxLength(20);
            entity.Property(e => e.Backend).HasMaxLength(50);
            entity.Property(e => e.TotalCost).HasPrecision(14, 2);
            entity.Property(e => e.ClassicalBaselineCost).HasPrecision(14, 2);
            entity.HasIndex(e => e.CreatedUtc);
            entity.HasIndex(e => e.Status);
        });

        modelBuilder.Entity<RosterAssignment>(entity =>
        {
            entity.HasKey(e => e.RosterAssignmentId);
            entity.Property(e => e.AssignmentCost).HasPrecision(12, 2);
            entity.Property(e => e.Source).HasMaxLength(20);
            entity.HasOne(e => e.RosterRun)
                .WithMany(r => r.Assignments)
                .HasForeignKey(e => e.RosterRunId)
                .OnDelete(DeleteBehavior.Cascade);
            entity.HasOne(e => e.Flight).WithMany().HasForeignKey(e => e.FlightId).OnDelete(DeleteBehavior.Restrict);
            entity.HasOne(e => e.CrewMember).WithMany().HasForeignKey(e => e.CrewMemberId).OnDelete(DeleteBehavior.Restrict);
            entity.HasIndex(e => new { e.RosterRunId, e.FlightId });
        });

        modelBuilder.Entity<Customer>(entity =>
        {
            entity.HasKey(e => e.CustomerId);

            entity.Property(e => e.FirstName)
                .IsRequired()
                .HasMaxLength(100);

            entity.Property(e => e.LastName)
                .IsRequired()
                .HasMaxLength(100);

            entity.Property(e => e.Email)
                .IsRequired()
                .HasMaxLength(255);

            entity.Property(e => e.PhoneNumber)
                .HasMaxLength(20);

            entity.Property(e => e.Address)
                .HasMaxLength(255);

            entity.Property(e => e.City)
                .HasMaxLength(100);

            entity.Property(e => e.State)
                .HasMaxLength(50);

            entity.Property(e => e.PostalCode)
                .HasMaxLength(20);

            entity.Property(e => e.Country)
                .HasMaxLength(100);

            entity.Property(e => e.Status)
                .IsRequired()
                .HasMaxLength(20)
                .HasDefaultValue("Active");

            entity.Property(e => e.CreatedDate)
                .HasDefaultValueSql("CURRENT_TIMESTAMP");

            entity.Property(e => e.UpdatedDate)
                .HasDefaultValueSql("CURRENT_TIMESTAMP");

            entity.Property(e => e.IsDeleted)
                .HasDefaultValue(false);

            entity.HasIndex(e => e.Email).IsUnique();
            entity.HasIndex(e => e.FirstName);
            entity.HasIndex(e => e.LastName);
            entity.HasIndex(e => e.Status);
            entity.HasIndex(e => e.City);
            entity.HasIndex(e => e.IsDeleted);
        });
    }
}
