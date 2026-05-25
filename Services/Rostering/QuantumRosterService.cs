using System.Text.Json;
using blazor_project.Data;
using blazor_project.Models.Domain;
using Microsoft.EntityFrameworkCore;

namespace blazor_project.Services.Rostering;

public sealed class QuantumRosterService : IQuantumRosterService
{
    private readonly ApplicationDbContext _db;
    private readonly QuantumRosterClient _client;
    private readonly ILogger<QuantumRosterService> _log;

    public QuantumRosterService(ApplicationDbContext db, QuantumRosterClient client, ILogger<QuantumRosterService> log)
    {
        _db = db;
        _client = client;
        _log = log;
    }

    public async Task<RosterRun> RunAsync(
        DateTime periodStartUtc,
        DateTime periodEndUtc,
        string mode,
        string? backend,
        int qaoaReps,
        int clusterSize,
        CancellationToken ct = default)
    {
        var flights = await _db.Flights
            .Where(f => !f.IsDeleted && f.DepartureUtc >= periodStartUtc && f.DepartureUtc < periodEndUtc)
            .OrderBy(f => f.DepartureUtc)
            .ToListAsync(ct);

        var crew = await _db.CrewMembers
            .Where(c => !c.IsDeleted)
            .ToListAsync(ct);

        var run = new RosterRun
        {
            CreatedUtc = DateTime.UtcNow,
            PeriodStartUtc = periodStartUtc,
            PeriodEndUtc = periodEndUtc,
            Status = "Running",
            Backend = mode == "ibm" ? (backend ?? "ibm_auto") : "simulator",
            QaoaReps = qaoaReps,
            ClusterSize = clusterSize,
        };
        _db.RosterRuns.Add(run);
        await _db.SaveChangesAsync(ct);

        if (flights.Count == 0 || crew.Count == 0)
        {
            run.Status = "Failed";
            run.ErrorMessage = flights.Count == 0 ? "No flights in the selected period" : "No crew available";
            await _db.SaveChangesAsync(ct);
            return run;
        }

        var request = new SolverRequest(
            Flights: flights.Select(f => new SolverFlight(
                f.FlightId, f.FlightNumber, f.Origin, f.Destination,
                DateTime.SpecifyKind(f.DepartureUtc, DateTimeKind.Utc),
                DateTime.SpecifyKind(f.ArrivalUtc, DateTimeKind.Utc),
                f.AircraftType, f.RequiredCrew, (double)f.BaseCost)).ToList(),
            Crew: crew.Select(c => new SolverCrew(
                c.CrewMemberId, c.EmployeeCode, c.FullName, c.Role, c.HomeBase,
                (double)c.HourlyRate, (double)c.OvertimeMultiplier, c.MaxDutyHoursPerWeek)).ToList(),
            PeriodStartUtc: periodStartUtc,
            PeriodEndUtc: periodEndUtc,
            Mode: mode,
            Backend: backend,
            QaoaReps: qaoaReps,
            ClusterSize: clusterSize,
            DeadheadPenalty: 200.0,
            OvertimeThresholdHours: 40.0);

        try
        {
            var resp = await _client.SolveAsync(request, ct);

            if (resp.Status != "completed")
            {
                run.Status = "Failed";
                run.ErrorMessage = resp.Error ?? "Solver returned non-completed status";
                await _db.SaveChangesAsync(ct);
                return run;
            }

            run.TotalCost = (decimal)resp.TotalCost;
            run.ClassicalBaselineCost = (decimal)resp.ClassicalBaselineCost;
            run.QuantumClustersSolved = resp.QuantumClusters.Count;
            run.Backend = resp.Backend;
            run.Status = "Completed";
            run.RawSolverPayload = JsonSerializer.Serialize(new
            {
                resp.QuantumClusters,
                resp.Backend,
            });

            foreach (var a in resp.Assignments)
            {
                run.Assignments.Add(new RosterAssignment
                {
                    FlightId = a.FlightId,
                    CrewMemberId = a.CrewMemberId,
                    AssignmentCost = (decimal)a.AssignmentCost,
                    IsOvertime = a.IsOvertime,
                    IsDeadhead = a.IsDeadhead,
                    Source = a.Source,
                });
            }
            await _db.SaveChangesAsync(ct);
        }
        catch (Exception ex)
        {
            _log.LogError(ex, "Roster run {RunId} failed", run.RosterRunId);
            run.Status = "Failed";
            run.ErrorMessage = ex.Message;
            await _db.SaveChangesAsync(ct);
        }

        return run;
    }

    public Task<RosterRun?> GetAsync(int runId, CancellationToken ct = default)
        => _db.RosterRuns
            .Include(r => r.Assignments).ThenInclude(a => a.Flight)
            .Include(r => r.Assignments).ThenInclude(a => a.CrewMember)
            .FirstOrDefaultAsync(r => r.RosterRunId == runId, ct);

    public Task<List<RosterRun>> ListAsync(int take = 20, CancellationToken ct = default)
        => _db.RosterRuns
            .OrderByDescending(r => r.CreatedUtc)
            .Take(take)
            .ToListAsync(ct);
}
