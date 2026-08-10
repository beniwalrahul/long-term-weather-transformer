import { useEffect, useState } from "react";
import axios from "axios";
import {
  Search,
  MapPin,
  Wind,
  Droplets,
  CloudRain,
  Thermometer,
  BrainCircuit,
  Activity,
  RefreshCw,
} from "lucide-react";

const API = "/api";

function Stat({ icon: Icon, label, value, suffix = "" }) {
  return (
    <div className="stat">
      <div className="stat-icon"><Icon size={18} /></div>
      <div>
        <span>{label}</span>
        <strong>{value ?? "—"}{value != null ? suffix : ""}</strong>
      </div>
    </div>
  );
}

function AverageCard({ days, data }) {
  return (
    <div className="average-card">
      <div className="average-top">
        <div>
          <span className="eyebrow">AVERAGE OUTLOOK</span>
          <h3>{days}-Day Weather</h3>
        </div>
        <div className="average-pill">{days}D</div>
      </div>
      <div className="average-temp">{data?.avgTemp ?? "—"}°</div>
      <p>Historical daily average</p>
      <div className="mini-grid">
        <span>Low <b>{data?.minTemp ?? "—"}°</b></span>
        <span>High <b>{data?.maxTemp ?? "—"}°</b></span>
        <span>Rain <b>{data?.rain ?? "—"} mm/day</b></span>
        <span>Humidity <b>{data?.humidity ?? "—"}%</b></span>
      </div>
    </div>
  );
}

function ForecastCard({ day }) {
  const date = new Date(day.date + "T12:00:00");
  return (
    <div className="forecast-card">
      <div className="day-name">
        {date.toLocaleDateString(undefined, { weekday: "short" })}
      </div>
      <div className="day-date">
        {date.toLocaleDateString(undefined, { day: "2-digit", month: "short" })}
      </div>
      <div className="weather-icon">{day.icon}</div>
      <div className="condition">{day.condition}</div>
      <div className="temps">
        <b>{Math.round(day.max)}°</b>
        <span>{Math.round(day.min)}°</span>
      </div>
      <div className="rain-line"><CloudRain size={13} /> {day.rain ?? 0} mm</div>
      <div className="rain-line"><Droplets size={13} /> {day.rainChance ?? 0}%</div>
    </div>
  );
}

function App() {
  const [query, setQuery] = useState("Jaipur");
  const [location, setLocation] = useState(null);
  const [weather, setWeather] = useState(null);
  const [suggestions, setSuggestions] = useState([]);
  const [showSuggestions, setShowSuggestions] = useState(false);
  const [loading, setLoading] = useState(false);
  const [suggestionLoading, setSuggestionLoading] = useState(false);
  const [error, setError] = useState("");

  async function loadLocation(selectedLocation) {
    if (!selectedLocation) return;
    setLoading(true);
    setError("");
    setShowSuggestions(false);
    setSuggestions([]);
    setQuery(selectedLocation.name || "");
    try {
      setLocation(selectedLocation);
      const result = await axios.get(`${API}/weather`, {
        params: {
          lat: selectedLocation.latitude,
          lon: selectedLocation.longitude,
          timezone: selectedLocation.timezone || "auto",
        },
      });
      setWeather(result.data);
    } catch (e) {
      setError(e?.response?.data?.error || e?.message || "Unable to load weather.");
    } finally {
      setLoading(false);
    }
  }

  async function load(place = query) {
    if (!place.trim()) return;
    setLoading(true);
    setError("");
    setShowSuggestions(false);
    try {
      const search = await axios.get(`${API}/search`, { params: { q: place } });
      await loadLocation(search.data);
    } catch (e) {
      setError(e?.response?.data?.error || e?.message || "Unable to load weather.");
      setLoading(false);
    }
  }

  useEffect(() => {
    const value = query.trim();
    if (value.length < 2 || (location && value === location.name)) {
      setSuggestions([]);
      setShowSuggestions(false);
      return;
    }

    let cancelled = false;
    const timer = setTimeout(async () => {
      setSuggestionLoading(true);
      try {
        const result = await axios.get(`${API}/search/suggestions`, {
          params: { q: value },
        });
        if (!cancelled) {
          setSuggestions(result.data || []);
          setShowSuggestions(true);
        }
      } catch {
        if (!cancelled) setSuggestions([]);
      } finally {
        if (!cancelled) setSuggestionLoading(false);
      }
    }, 300);

    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [query, location]);

  useEffect(() => {
    load("Jaipur");
  }, []);

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="brand">
          <div className="brand-mark">W</div>
          <div>
            <b>Weather<span>AI</span></b>
            <small>LONG-TERM FORECASTING</small>
          </div>
        </div>
        <div className="top-note">
          <BrainCircuit size={16} />
          Transformer powered
        </div>
      </header>

      <main>
        <section className="hero">
          <div className="hero-copy">
            <span className="eyebrow"> WEATHER SITE</span>
            <h1>See the Weather<br />of 14 days.</h1>
            <p>
              Write city name to see the weather
            </p>
            <div className="search-wrap">
              <form className="search" onSubmit={(e) => { e.preventDefault(); load(); }}>
                <Search size={20} />
                <input
                  value={query}
                  onFocus={() => suggestions.length > 0 && setShowSuggestions(true)}
                  onChange={(e) => {
                    setQuery(e.target.value);
                    setError("");
                  }}
                  placeholder="Search an Indian city..."
                  autoComplete="off"
                />
                <button type="submit" disabled={loading}>
                  {loading ? <RefreshCw className="spin" size={18} /> : "Search"}
                </button>
              </form>

              {showSuggestions && (suggestions.length > 0 || suggestionLoading) && (
                <div className="suggestions">
                  {suggestionLoading && <div className="suggestion-status">Finding Indian cities...</div>}
                  {suggestions.map((item, index) => (
                    <button
                      className="suggestion-item"
                      type="button"
                      key={`${item.latitude}-${item.longitude}-${index}`}
                      onMouseDown={(e) => e.preventDefault()}
                      onClick={() => loadLocation(item)}
                    >
                      <span className="suggestion-icon"><MapPin size={16} /></span>
                      <span className="suggestion-text">
                        <strong>{item.name}</strong>
                        <small>
                          {[item.admin1, item.country].filter(Boolean).join(", ")}
                        </small>
                      </span>
                    </button>
                  ))}
                </div>
              )}
            </div>
            {error && <div className="error">{error}</div>}
          </div>

          {weather && (
            <div className="current-card">
              <div className="current-location">
                <MapPin size={15} /> {location?.name}, {location?.country}
              </div>
              <div className="current-main">
                <div className="big-icon">{weather.current.icon}</div>
                <div>
                  <div className="current-temp">{Math.round(weather.current.temperature)}°</div>
                  <div className="current-condition">{weather.current.condition}</div>
                </div>
              </div>
              <div className="current-stats">
                <Stat icon={Thermometer} label="Feels like" value={Math.round(weather.current.apparent)} suffix="°" />
                <Stat icon={Droplets} label="Humidity" value={weather.current.humidity} suffix="%" />
                <Stat icon={Wind} label="Wind" value={Math.round(weather.current.wind)} suffix=" km/h" />
                <Stat icon={CloudRain} label="Rain" value={weather.current.rain} suffix=" mm" />
              </div>
            </div>
          )}
        </section>

        {weather && (
          <>
            <section className="section-head">
              <div>
                <span className="eyebrow">OPERATIONAL FORECAST</span>
                <h2>14-day forecast</h2>
              </div>
              <span className="source-badge"><Activity size={14} /> Live weather model</span>
            </section>

            <section className="forecast-strip">
              {weather.forecast14.map((day) => <ForecastCard key={day.date} day={day} />)}
            </section>

            <section className="panel ml-panel">
              <div className="panel-head">
                <div>
                  <span className="eyebrow">MACHINE LEARNING</span>
                  <h3>Transformer forecast</h3>
                </div>
                <BrainCircuit size={20} />
              </div>
              <p className="panel-description">
               
              </p>
              <div className="ml-summary">
                <div><b>{weather.transformerSummary.avgTemp}°C</b><span>ML avg temperature</span></div>
                <div><b>{weather.transformerSummary.avgRain} mm</b><span>ML avg rain/day</span></div>
              </div>
            </section>

            <section className="section-head long-head">
              <div>
                <span className="eyebrow">LONG-RANGE VIEW</span>
                <h2>30 & 60-day averages</h2>
              </div>
       
            </section>

            <section className="average-grid">
              <AverageCard days={30} data={weather.average30} />
              <AverageCard days={60} data={weather.average60} />
            </section>
          </>
        )}
      </main>
    </div>
  );
}

export default App;
