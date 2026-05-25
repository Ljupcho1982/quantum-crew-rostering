namespace blazor_project.Models.Domain;

public class RosterAssignment
{
    public int RosterAssignmentId { get; set; }
    public int RosterRunId { get; set; }
    public RosterRun? RosterRun { get; set; }
    public int FlightId { get; set; }
    public Flight? Flight { get; set; }
    public int CrewMemberId { get; set; }
    public CrewMember? CrewMember { get; set; }
    public decimal AssignmentCost { get; set; }
    public bool IsOvertime { get; set; }
    public bool IsDeadhead { get; set; }
    public string Source { get; set; } = "classical"; // classical | quantum
}
