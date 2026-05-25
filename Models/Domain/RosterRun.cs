namespace blazor_project.Models.Domain;

public class RosterRun
{
    public int RosterRunId { get; set; }
    public DateTime CreatedUtc { get; set; } = DateTime.UtcNow;
    public DateTime PeriodStartUtc { get; set; }
    public DateTime PeriodEndUtc { get; set; }
    public string Status { get; set; } = "Pending"; // Pending, Running, Completed, Failed
    public string? ErrorMessage { get; set; }
    public string Backend { get; set; } = "simulator"; // simulator | ibm_<device>
    public int QaoaReps { get; set; } = 2;
    public int ClusterSize { get; set; } = 12;
    public decimal? TotalCost { get; set; }
    public decimal? ClassicalBaselineCost { get; set; }
    public int? QuantumClustersSolved { get; set; }
    public string? RawSolverPayload { get; set; }

    public List<RosterAssignment> Assignments { get; set; } = new();
}
