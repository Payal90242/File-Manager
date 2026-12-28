from datetime import datetime, timezone
import math
import sqlite3
import time
import folium
import requests


def init_db(db_path: str = "location_history.db") -> sqlite3.Connection:
    conn = sqlite3.connect(db_path)
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS locations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp TEXT NOT NULL,
            latitude REAL NOT NULL,
            longitude REAL NOT NULL,
            city TEXT,
            country TEXT,
            source TEXT NOT NULL,
            distance_m REAL NOT NULL,
            inside_geofence INTEGER NOT NULL
        )
        """
    )
    conn.commit()
    return conn


def fetch_ip_location(ip_address: str = "") -> dict:
    """Fetch latitude, longitude, city, and country via ip-api.com."""
    url = f"http://ip-api.com{ip_address}"
    response = requests.get(
        url,
        params={"fields": "status,message,country,city,lat,lon"},
        timeout=5,
    )
    response.raise_for_status()
    data = response.json()

    if data.get("status") != "success":
        raise RuntimeError(f"Geolocation lookup failed: {data.get('message')}")

    return {
        "timestamp": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "latitude": float(data["lat"]),
        "longitude": float(data["lon"]),
        "city": data.get("city", "Unknown"),
        "country": data.get("country", "Unknown"),
        "source": "ip-api",
    }


def haversine_meters(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Calculate great-circle distance in meters between two WGS84 points."""
    earth_radius_m = 6_371_000
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lon2 - lon1)

    a = (
        math.sin(d_phi / 2) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2) ** 2
    )
    return 2 * earth_radius_m * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def check_geofence(point: dict, fence: dict) -> tuple[bool, float]:
    """Return (is_inside, distance_from_center_meters)."""
    distance = haversine_meters(
        point["latitude"],
        point["longitude"],
        fence["lat"],
        fence["lon"],
    )
    return distance <= fence["radius_m"], round(distance, 2)


def log_location(
    conn: sqlite3.Connection, point: dict, inside: bool, distance_m: float
) -> None:
    conn.execute(
        """
        INSERT INTO locations (
            timestamp, latitude, longitude, city, country, source, distance_m, inside_geofence
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            point["timestamp"],
            point["latitude"],
            point["longitude"],
            point["city"],
            point["country"],
            point["source"],
            distance_m,
            int(inside),
        ),
    )
    conn.commit()


def build_map(
    conn: sqlite3.Connection,
    fence: dict,
    output_html: str = "tracking_map.html",
) -> str:
    rows = conn.execute(
        """
        SELECT timestamp, latitude, longitude, city, country, source, distance_m, inside_geofence
        FROM locations
        ORDER BY id ASC
        """
    ).fetchall()

    if not rows:
        raise ValueError("No logged coordinates available to plot.")

    latest_lat, latest_lon = rows[-1][1], rows[-1][2]
    track_map = folium.Map(location=[latest_lat, latest_lon], zoom_start=13)

    # Draw geofence boundary
    folium.Circle(
        location=[fence["lat"], fence["lon"]],
        radius=fence["radius_m"],
        color="#2563eb",
        fill=True,
        fill_opacity=0.12,
        popup=f"Geofence: {fence['name']} ({fence['radius_m']} m)",
    ).add_to(track_map)

    route_coords = []
    for idx, row in enumerate(rows):
        ts, lat, lon, city, country, source, dist_m, inside = row
        route_coords.append([lat, lon])

        if idx == len(rows) - 1:
            color = "green" if inside else "red"
        else:
            color = "blue" if inside else "orange"

        status_label = "INSIDE" if inside else "OUTSIDE"
        popup_html = (
            f"<b>{city}, {country}</b><br>"
            f"Coords: {lat:.5f}, {lon:.5f}<br>"
            f"Time (UTC): {ts}<br>"
            f"Source: {source}<br>"
            f"Geofence: {status_label} ({dist_m} m)"
        )
        folium.Marker(
            location=[lat, lon],
            popup=folium.Popup(popup_html, max_width=260),
            icon=folium.Icon(color=color, icon="info-sign"),
        ).add_to(track_map)

    if len(route_coords) > 1:
        folium.PolyLine(
            locations=route_coords,
            color="#1d4ed8",
            weight=4,
            opacity=0.8,
            tooltip="Tracked route",
        ).add_to(track_map)

    track_map.save(output_html)
    return output_html


def run_tracker(
    fence: dict,
    samples: list[dict] | None = None,
    poll_count: int = 1,
    interval_sec: int = 5,
) -> None:
    conn = init_db()
    try:
        points = samples if samples is not None else []
        if not points:
            for i in range(poll_count):
                points.append(fetch_ip_location())
                if i < poll_count - 1:
                    time.sleep(interval_sec)

        for point in points:
            inside, dist_m = check_geofence(point, fence)
            log_location(conn, point, inside, dist_m)
            if not inside:
                print(
                    f"[ALERT] Outside '{fence['name']}' by {dist_m - fence['radius_m']:.1f} m "
                    f"at ({point['latitude']:.5f}, {point['longitude']:.5f}) "
                    f"[{point['city']}, {point['country']}]"
                )
            else:
                print(
                    f"[OK] Inside '{fence['name']}' ({dist_m:.1f} m from center) "
                    f"[{point['city']}, {point['country']}]"
                )

        map_file = build_map(conn, fence)
        print(f"Interactive map saved to {map_file}")
    finally:
        conn.close()


if __name__ == "__main__":
    geofence = {
        "name": "Udaipur City Center",
        "lat": 24.5854,
        "lon": 73.7125,
        "radius_m": 2500,
    }

    # Simulated GPS stream to test route drawing and geofence breach detection.
    # Pass samples=None to query your live IP location via fetch_ip_location().
    demo_gps_stream = [
        {
            "timestamp": "2026-12-28T10:00:00+00:00",
            "latitude": 24.5796,
            "longitude": 73.6835,
            "city": "Udaipur",
            "country": "India",
            "source": "gps",
        },
        {
            "timestamp": "2026-12-28T10:05:00+00:00",
            "latitude": 24.5854,
            "longitude": 73.7125,
            "city": "Udaipur",
            "country": "India",
            "source": "gps",
        },
        {
            "timestamp": "2026-12-28T10:12:00+00:00",
            "latitude": 24.6180,
            "longitude": 73.7410,
            "city": "Udaipur",
            "country": "India",
            "source": "gps",
        },
    ]

    run_tracker(fence=geofence, samples=demo_gps_stream)
