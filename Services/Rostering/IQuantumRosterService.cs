using blazor_project.Models.Domain;

namespace blazor_project.Services.Rostering;

public interface IQuantumRosterService
{
    Task<RosterRun> RunAsync(
        DateTime periodStartUtc,
        DateTime periodEndUtc,
        string mode,
        string? backend,
        int qaoaReps,
        int clusterSize,
        CancellationToken ct = default);

    Task<RosterRun?> GetAsync(int runId, CancellationToken ct = default);

    Task<List<RosterRun>> ListAsync(int take = 20, CancellationToken ct = default);
}
