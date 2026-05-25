using System.Net.Http.Json;
using System.Text.Json;
using System.Text.Json.Serialization;

namespace blazor_project.Services.Rostering;

public sealed class QuantumRosterClient
{
    private readonly HttpClient _http;
    private static readonly JsonSerializerOptions JsonOpts = new()
    {
        PropertyNamingPolicy = JsonNamingPolicy.SnakeCaseLower,
        DefaultIgnoreCondition = JsonIgnoreCondition.WhenWritingNull,
    };

    public QuantumRosterClient(HttpClient http)
    {
        _http = http;
    }

    public async Task<SolverHealth?> GetHealthAsync(CancellationToken ct = default)
    {
        try
        {
            return await _http.GetFromJsonAsync<SolverHealth>("/health", JsonOpts, ct);
        }
        catch
        {
            return null;
        }
    }

    public async Task<SolverResponse> SolveAsync(SolverRequest request, CancellationToken ct = default)
    {
        var resp = await _http.PostAsJsonAsync("/roster/solve", request, JsonOpts, ct);
        resp.EnsureSuccessStatusCode();
        var body = await resp.Content.ReadFromJsonAsync<SolverResponse>(JsonOpts, ct);
        return body ?? throw new InvalidOperationException("Empty response from solver");
    }
}

public sealed record SolverHealth(string Status, bool IbmTokenPresent, string DefaultMode);

public sealed record SolverRequest(
    List<SolverFlight> Flights,
    List<SolverCrew> Crew,
    DateTime PeriodStartUtc,
    DateTime PeriodEndUtc,
    string Mode,                 // "simulator" | "ibm"
    string? Backend,
    int QaoaReps,
    int ClusterSize,
    double DeadheadPenalty,
    double OvertimeThresholdHours);

public sealed record SolverFlight(
    int FlightId,
    string FlightNumber,
    string Origin,
    string Destination,
    DateTime DepartureUtc,
    DateTime ArrivalUtc,
    string AircraftType,
    int RequiredCrew,
    double BaseCost);

public sealed record SolverCrew(
    int CrewMemberId,
    string EmployeeCode,
    string FullName,
    string Role,
    string HomeBase,
    double HourlyRate,
    double OvertimeMultiplier,
    int MaxDutyHoursPerWeek);

public sealed record SolverResponse(
    string Status,
    string? Error,
    double TotalCost,
    double ClassicalBaselineCost,
    List<SolverAssignment> Assignments,
    List<SolverClusterReport> QuantumClusters,
    string Backend);

public sealed record SolverAssignment(
    int FlightId,
    int CrewMemberId,
    double AssignmentCost,
    bool IsOvertime,
    bool IsDeadhead,
    string Source);

public sealed record SolverClusterReport(
    int ClusterIndex,
    List<int> Flights,
    List<int> CandidateCrew,
    int QubitsUsed,
    int QaoaReps,
    double ClassicalCost,
    double QuantumCost,
    double Improvement,
    string Backend);
