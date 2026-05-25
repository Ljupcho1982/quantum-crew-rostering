namespace blazor_project.Models.Domain;

public class Flight
{
    public int FlightId { get; set; }
    public string FlightNumber { get; set; } = string.Empty;
    public string Origin { get; set; } = string.Empty;
    public string Destination { get; set; } = string.Empty;
    public DateTime DepartureUtc { get; set; }
    public DateTime ArrivalUtc { get; set; }
    public string AircraftType { get; set; } = string.Empty;
    public int RequiredCrew { get; set; } = 1;
    public decimal BaseCost { get; set; }
    public bool IsDeleted { get; set; }

    public TimeSpan Duration => ArrivalUtc - DepartureUtc;
}
