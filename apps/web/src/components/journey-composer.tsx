"use client";

import { ArrowRight, CalendarDays, CarFront, MapPin, Route } from "lucide-react";
import { useRouter } from "next/navigation";
import { FormEvent, useState } from "react";

export const journeyPlaces = {
  pune: { label: "Pune, Maharashtra", lat: 18.5204, lon: 73.8567 },
  goa: { label: "Panaji, Goa", lat: 15.4909, lon: 73.8278 },
  mumbai: { label: "Mumbai, Maharashtra", lat: 19.076, lon: 72.8777 },
  bengaluru: { label: "Bengaluru, Karnataka", lat: 12.9716, lon: 77.5946 },
  jaipur: { label: "Jaipur, Rajasthan", lat: 26.9124, lon: 75.7873 },
  delhi: { label: "New Delhi", lat: 28.6139, lon: 77.209 },
  udaipur: { label: "Udaipur, Rajasthan", lat: 24.5854, lon: 73.7125 },
  kochi: { label: "Kochi, Kerala", lat: 9.9312, lon: 76.2673 },
} as const;

type PlaceKey = keyof typeof journeyPlaces;

export function JourneyComposer() {
  const router = useRouter();
  const [origin, setOrigin] = useState<PlaceKey>("pune");
  const [destination, setDestination] = useState<PlaceKey>("goa");
  const [vehicle, setVehicle] = useState("car");
  const [date, setDate] = useState("");
  const [error, setError] = useState<string | null>(null);

  function submit(event: FormEvent) {
    event.preventDefault();
    if (origin === destination) {
      setError("Choose two different places to build a journey.");
      return;
    }
    setError(null);
    const from = journeyPlaces[origin];
    const to = journeyPlaces[destination];
    const query = new URLSearchParams({
      from: origin,
      to: destination,
      originLat: String(from.lat),
      originLon: String(from.lon),
      destinationLat: String(to.lat),
      destinationLon: String(to.lon),
      name: `${from.label.split(",")[0]} to ${to.label.split(",")[0]}`,
      vehicle,
    });
    if (date) query.set("date", date);
    router.push(`/pilot/trips?${query}`);
  }

  return (
    <form onSubmit={submit} className="route-composer" aria-label="Plan a road journey">
      <div className="route-composer__field">
        <span className="route-composer__icon route-composer__icon--green"><MapPin size={18} aria-hidden="true" /></span>
        <label><span>Starting from</span><select value={origin} onChange={(event) => setOrigin(event.target.value as PlaceKey)}>{Object.entries(journeyPlaces).map(([key, place]) => <option key={key} value={key}>{place.label}</option>)}</select></label>
      </div>
      <div className="route-composer__rail" aria-hidden="true"><span /><span /></div>
      <div className="route-composer__field">
        <span className="route-composer__icon route-composer__icon--orange"><Route size={18} aria-hidden="true" /></span>
        <label><span>Going to</span><select value={destination} onChange={(event) => setDestination(event.target.value as PlaceKey)}>{Object.entries(journeyPlaces).map(([key, place]) => <option key={key} value={key}>{place.label}</option>)}</select></label>
      </div>
      <div className="route-composer__field route-composer__field--compact">
        <span className="route-composer__icon"><CarFront size={18} aria-hidden="true" /></span>
        <label><span>Travel mode</span><select value={vehicle} onChange={(event) => setVehicle(event.target.value)}><option value="motorcycle">Motorcycle</option><option value="car">Car</option><option value="suv">SUV</option><option value="van">Van</option><option value="campervan">Campervan</option><option value="motorhome">Motorhome</option></select></label>
      </div>
      <div className="route-composer__field route-composer__field--compact">
        <span className="route-composer__icon"><CalendarDays size={18} aria-hidden="true" /></span>
        <label><span>Leaving</span><input type="date" value={date} onChange={(event) => setDate(event.target.value)} /></label>
      </div>
      <button className="route-composer__submit">Build my route <ArrowRight size={18} aria-hidden="true" /></button>
      {error ? <p className="route-composer__error" role="alert">{error}</p> : null}
    </form>
  );
}
