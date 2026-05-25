namespace blazor_project.Models.Domain;

public class CrewMember
{
    public int CrewMemberId { get; set; }
    public string EmployeeCode { get; set; } = string.Empty;
    public string FirstName { get; set; } = string.Empty;
    public string LastName { get; set; } = string.Empty;
    public string Role { get; set; } = "FlightAttendant"; // Captain, FirstOfficer, FlightAttendant
    public string HomeBase { get; set; } = string.Empty;
    public decimal HourlyRate { get; set; }
    public decimal OvertimeMultiplier { get; set; } = 1.5m;
    public int MaxDutyHoursPerWeek { get; set; } = 40;
    public bool IsDeleted { get; set; }

    public string FullName => $"{FirstName} {LastName}".Trim();
}
