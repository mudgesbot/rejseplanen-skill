#!/usr/bin/env python3
"""Rejseplanen CLI - Danish public transport departures, arrivals, and trip planning.

Uses the Rejseplanen API 2.0 (HAFAS mgate format).
"""

import argparse
import json
import re
import socket
import ssl
import sys
from datetime import datetime

# API Configuration
API_HOST = "rejseplanen.dk"
API_IP = "13.248.198.42"  # Fallback IP if DNS fails
API_PATH = "/bin/iphone.exe"

AUTH = {"type": "AID", "aid": "j1sa92pcj72ksh0-web"}
CLIENT = {"id": "DK", "type": "WEB", "name": "rejseplanwebapp", "l": "vs_webapp", "v": "1.0.5"}


def api_request(method: str, req: dict) -> dict:
    """Make a request to the Rejseplanen HAFAS API using raw sockets."""
    payload = json.dumps({
        "svcReqL": [{"meth": method, "req": req}],
        "client": CLIENT,
        "ver": "1.57",
        "lang": "dan",
        "auth": AUTH
    })
    
    # Use IP directly to avoid DNS timeout issues in some environments
    ip = API_IP
    
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.settimeout(15)
    sock.connect((ip, 443))
    
    context = ssl.create_default_context()
    ssock = context.wrap_socket(sock, server_hostname=API_HOST)
    
    http_req = (
        f"POST {API_PATH} HTTP/1.1\r\n"
        f"Host: {API_HOST}\r\n"
        f"Content-Type: application/json\r\n"
        f"Content-Length: {len(payload)}\r\n"
        f"Accept-Encoding: identity\r\n"
        f"Connection: close\r\n"
        f"\r\n"
        f"{payload}"
    )
    
    ssock.send(http_req.encode())
    
    resp = b""
    while True:
        chunk = ssock.recv(4096)
        if not chunk:
            break
        resp += chunk
    ssock.close()
    
    # Parse response
    txt = resp.decode("utf-8", errors="replace")
    header_end = txt.find("\r\n\r\n")
    if header_end == -1:
        raise Exception("Invalid HTTP response")
    
    body = txt[header_end + 4:]
    # Remove chunked transfer encoding markers
    body = re.sub(r"^[0-9a-fA-F]+\r\n", "", body, flags=re.MULTILINE)
    body = body.replace("\r\n", "")
    
    # Extract JSON object
    start = body.find("{")
    if start == -1:
        raise Exception("No JSON in response")
    
    depth = 0
    end = 0
    for i, ch in enumerate(body[start:]):
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
        if depth == 0 and i > 0:
            end = start + i + 1
            break
    
    data = json.loads(body[start:end])
    
    # Check for service errors
    if "svcResL" in data and len(data["svcResL"]) > 0:
        svc_res = data["svcResL"][0]
        if svc_res.get("err") and svc_res.get("err") != "OK":
            raise Exception(f"API Error: {svc_res.get('errTxt', svc_res.get('err'))}")
        return svc_res.get("res", {})
    
    return {}


def search_location(query: str) -> list:
    """Search for stations/locations."""
    result = api_request("LocMatch", {
        "input": {
            "loc": {"name": f"{query}?", "type": "S"},
            "maxLoc": 15,
            "field": "S"
        }
    })
    return result.get("match", {}).get("locL", [])


def get_station_id(name: str) -> tuple:
    """Get station info from name. Returns (extId, name)."""
    stops = search_location(name)
    if stops:
        return (stops[0].get("extId"), stops[0].get("name"))
    return (None, None)


def get_departures(station: str, trains_only: bool = False, buses_only: bool = False,
                   to_filter: str | None = None, time_str: str | None = None,
                   date_str: str | None = None) -> list:
    """Get departures from a station."""
    ext_id, station_name = get_station_id(station)
    if not ext_id:
        print(f"Station not found: {station}", file=sys.stderr)
        return []
    
    now = datetime.now()
    date = date_str.replace("-", "") if date_str else now.strftime("%Y%m%d")
    time = time_str.replace(":", "") + "00" if time_str else now.strftime("%H%M00")
    
    # Product filter: trains (1+2+4+8+16) or buses (32) or all (4095)
    products = "4095"
    if trains_only:
        products = "31"  # 1+2+4+8+16
    elif buses_only:
        products = "32"
    
    result = api_request("StationBoard", {
        "stbLoc": {"extId": ext_id},
        "type": "DEP",
        "date": date,
        "time": time,
        "maxJny": 30,
        "jnyFltrL": [{"type": "PROD", "mode": "INC", "value": products}]
    })
    
    common = result.get("common", {})
    prods = common.get("prodL", [])
    jnys = result.get("jnyL", [])
    
    departures = []
    for jny in jnys:
        stb = jny.get("stbStop", {})
        prod_idx = jny.get("prodX", 0)
        prod = prods[prod_idx] if prod_idx < len(prods) else {}
        
        dep_time = stb.get("dTimeS", "")[:4]
        dep_rt = stb.get("dTimeR", "")[:4] if stb.get("dTimeR") else None
        
        time_fmt = f"{dep_time[:2]}:{dep_time[2:]}" if len(dep_time) >= 4 else dep_time
        time_rt_fmt = f"{dep_rt[:2]}:{dep_rt[2:]}" if dep_rt and len(dep_rt) >= 4 else None
        
        departures.append({
            "time": time_fmt,
            "rtTime": time_rt_fmt,
            "name": prod.get("name", "?"),
            "direction": jny.get("dirTxt", ""),
            "track": stb.get("dPlatfS") or stb.get("dPlatfR") or "",
            "cancelled": stb.get("dCncl", False)
        })
    
    # Filter by destination
    if to_filter:
        to_lower = to_filter.lower()
        departures = [d for d in departures if to_lower in d.get("direction", "").lower()]
    
    return departures


def get_arrivals(station: str, trains_only: bool = False, buses_only: bool = False,
                 from_filter: str | None = None, time_str: str | None = None,
                 date_str: str | None = None) -> list:
    """Get arrivals at a station."""
    ext_id, station_name = get_station_id(station)
    if not ext_id:
        print(f"Station not found: {station}", file=sys.stderr)
        return []
    
    now = datetime.now()
    date = date_str.replace("-", "") if date_str else now.strftime("%Y%m%d")
    time = time_str.replace(":", "") + "00" if time_str else now.strftime("%H%M00")
    
    products = "4095"
    if trains_only:
        products = "31"
    elif buses_only:
        products = "32"
    
    result = api_request("StationBoard", {
        "stbLoc": {"extId": ext_id},
        "type": "ARR",
        "date": date,
        "time": time,
        "maxJny": 30,
        "jnyFltrL": [{"type": "PROD", "mode": "INC", "value": products}]
    })
    
    common = result.get("common", {})
    prods = common.get("prodL", [])
    jnys = result.get("jnyL", [])
    
    arrivals = []
    for jny in jnys:
        stb = jny.get("stbStop", {})
        prod_idx = jny.get("prodX", 0)
        prod = prods[prod_idx] if prod_idx < len(prods) else {}
        
        arr_time = stb.get("aTimeS", "")[:4]
        arr_rt = stb.get("aTimeR", "")[:4] if stb.get("aTimeR") else None
        
        time_fmt = f"{arr_time[:2]}:{arr_time[2:]}" if len(arr_time) >= 4 else arr_time
        time_rt_fmt = f"{arr_rt[:2]}:{arr_rt[2:]}" if arr_rt and len(arr_rt) >= 4 else None
        
        arrivals.append({
            "time": time_fmt,
            "rtTime": time_rt_fmt,
            "name": prod.get("name", "?"),
            "origin": jny.get("dirTxt", ""),
            "track": stb.get("aPlatfS") or stb.get("aPlatfR") or "",
            "cancelled": stb.get("aCncl", False)
        })
    
    # Filter by origin
    if from_filter:
        from_lower = from_filter.lower()
        arrivals = [a for a in arrivals if from_lower in a.get("origin", "").lower()]
    
    return arrivals


def plan_trip(origin: str, destination: str, time_str: str | None = None,
              date_str: str | None = None) -> list:
    """Plan a trip between two stations."""
    orig_id, orig_name = get_station_id(origin)
    dest_id, dest_name = get_station_id(destination)
    
    if not orig_id:
        print(f"Origin not found: {origin}", file=sys.stderr)
        return []
    if not dest_id:
        print(f"Destination not found: {destination}", file=sys.stderr)
        return []
    
    now = datetime.now()
    date = date_str.replace("-", "") if date_str else now.strftime("%Y%m%d")
    time = time_str.replace(":", "") + "00" if time_str else now.strftime("%H%M00")
    
    result = api_request("TripSearch", {
        "depLocL": [{"extId": orig_id}],
        "arrLocL": [{"extId": dest_id}],
        "outDate": date,
        "outTime": time,
        "numF": 5,
        "getPasslist": True,
        "jnyFltrL": [{"type": "PROD", "mode": "INC", "value": "4095"}]
    })
    
    common = result.get("common", {})
    prods = common.get("prodL", [])
    locs = common.get("locL", [])
    cons = result.get("outConL", [])
    
    trips = []
    for con in cons:
        legs = []
        for sec in con.get("secL", []):
            dep = sec.get("dep", {})
            arr = sec.get("arr", {})
            dep_loc = locs[dep.get("locX", 0)] if dep.get("locX", 0) < len(locs) else {}
            arr_loc = locs[arr.get("locX", 0)] if arr.get("locX", 0) < len(locs) else {}
            
            leg = {
                "type": sec.get("type", ""),
                "Origin": {"name": dep_loc.get("name", "?"), "time": dep.get("dTimeS", "")[:4]},
                "Destination": {"name": arr_loc.get("name", "?"), "time": arr.get("aTimeS", "")[:4]}
            }
            
            if sec.get("type") == "JNY":
                jny = sec.get("jny", {})
                prod_idx = jny.get("prodX", 0)
                prod = prods[prod_idx] if prod_idx < len(prods) else {}
                leg["name"] = prod.get("name", "?")
                leg["direction"] = jny.get("dirTxt", "")
            
            legs.append(leg)
        trips.append({"Leg": legs})
    
    return trips


def format_departure(dep: dict) -> str:
    """Format a departure for display."""
    time = dep.get("time", "??:??")
    rt_time = dep.get("rtTime")
    name = dep.get("name", "?")
    direction = dep.get("direction", "?")
    track = dep.get("track", "")
    cancelled = dep.get("cancelled", False)
    
    delay = f" → {rt_time}" if rt_time and rt_time != time else ""
    track_str = f" [Spor {track}]" if track else ""
    cancel_str = " ❌ AFLYST" if cancelled else ""
    
    return f"{time}{delay} | {name} → {direction}{track_str}{cancel_str}"


def format_arrival(arr: dict) -> str:
    """Format an arrival for display."""
    time = arr.get("time", "??:??")
    rt_time = arr.get("rtTime")
    name = arr.get("name", "?")
    origin = arr.get("origin", "?")
    track = arr.get("track", "")
    cancelled = arr.get("cancelled", False)
    
    delay = f" → {rt_time}" if rt_time and rt_time != time else ""
    track_str = f" [Spor {track}]" if track else ""
    cancel_str = " ❌ AFLYST" if cancelled else ""
    
    return f"{time}{delay} | {name} fra {origin}{track_str}{cancel_str}"


def format_trip(trip: dict) -> str:
    """Format a trip for display."""
    legs = trip.get("Leg", [])
    if not legs:
        return "No legs found"
    
    first_leg = legs[0]
    last_leg = legs[-1]
    
    origin = first_leg.get("Origin", {}).get("name", "?")
    origin_time = first_leg.get("Origin", {}).get("time", "")
    dest = last_leg.get("Destination", {}).get("name", "?")
    dest_time = last_leg.get("Destination", {}).get("time", "")
    
    origin_fmt = f"{origin_time[:2]}:{origin_time[2:]}" if len(origin_time) >= 4 else origin_time
    dest_fmt = f"{dest_time[:2]}:{dest_time[2:]}" if len(dest_time) >= 4 else dest_time
    
    changes = sum(1 for leg in legs if leg.get("type") == "JNY") - 1
    changes = max(0, changes)
    
    lines = [f"🚂 {origin_fmt} {origin} → {dest_fmt} {dest}", f"   {changes} skift"]
    
    for leg in legs:
        leg_type = leg.get("type", "")
        leg_origin = leg.get("Origin", {}).get("name", "?")
        leg_origin_time = leg.get("Origin", {}).get("time", "")
        leg_dest = leg.get("Destination", {}).get("name", "?")
        leg_dest_time = leg.get("Destination", {}).get("time", "")
        
        lot = f"{leg_origin_time[:2]}:{leg_origin_time[2:]}" if len(leg_origin_time) >= 4 else leg_origin_time
        ldt = f"{leg_dest_time[:2]}:{leg_dest_time[2:]}" if len(leg_dest_time) >= 4 else leg_dest_time
        
        if leg_type == "WALK":
            lines.append(f"   🚶 Gå til {leg_dest}")
        elif leg_type == "JNY":
            leg_name = leg.get("name", "?")
            lines.append(f"   • {lot} {leg_name}: {leg_origin} → {ldt} {leg_dest}")
    
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description="Rejseplanen CLI - Danish public transport")
    subparsers = parser.add_subparsers(dest="command", help="Command")
    
    # Search
    search_p = subparsers.add_parser("search", help="Search for stations")
    search_p.add_argument("query", help="Station name to search")
    search_p.add_argument("--json", action="store_true", help="JSON output")
    
    # Departures
    dep_p = subparsers.add_parser("departures", help="Get departures from station")
    dep_p.add_argument("station", help="Station name")
    dep_p.add_argument("--trains", action="store_true", help="Trains only")
    dep_p.add_argument("--buses", action="store_true", help="Buses only")
    dep_p.add_argument("--to", dest="to_filter", help="Filter by destination")
    dep_p.add_argument("--time", help="Time (HH:MM)")
    dep_p.add_argument("--date", help="Date (YYYY-MM-DD)")
    dep_p.add_argument("--json", action="store_true", help="JSON output")
    
    # Arrivals
    arr_p = subparsers.add_parser("arrivals", help="Get arrivals at station")
    arr_p.add_argument("station", help="Station name")
    arr_p.add_argument("--trains", action="store_true", help="Trains only")
    arr_p.add_argument("--buses", action="store_true", help="Buses only")
    arr_p.add_argument("--from", dest="from_filter", help="Filter by origin")
    arr_p.add_argument("--time", help="Time (HH:MM)")
    arr_p.add_argument("--date", help="Date (YYYY-MM-DD)")
    arr_p.add_argument("--json", action="store_true", help="JSON output")
    
    # Trip
    trip_p = subparsers.add_parser("trip", help="Plan a trip")
    trip_p.add_argument("origin", help="Origin station")
    trip_p.add_argument("destination", help="Destination station")
    trip_p.add_argument("--time", help="Departure time (HH:MM)")
    trip_p.add_argument("--date", help="Date (YYYY-MM-DD)")
    trip_p.add_argument("--json", action="store_true", help="JSON output")
    
    args = parser.parse_args()
    
    if not args.command:
        parser.print_help()
        sys.exit(1)
    
    try:
        if args.command == "search":
            results = search_location(args.query)
            if args.json:
                print(json.dumps(results, indent=2, ensure_ascii=False))
            else:
                if not results:
                    print("No stations found")
                else:
                    for stop in results[:10]:
                        print(f"• {stop.get('name')} (ID: {stop.get('extId')})")
        
        elif args.command == "departures":
            deps = get_departures(args.station, args.trains, args.buses,
                                  args.to_filter, args.time, args.date)
            if args.json:
                print(json.dumps(deps, indent=2, ensure_ascii=False))
            else:
                if not deps:
                    print("No departures found")
                else:
                    print(f"Afgange fra {args.station}:\n")
                    for dep in deps[:15]:
                        print(format_departure(dep))
        
        elif args.command == "arrivals":
            arrs = get_arrivals(args.station, args.trains, args.buses,
                               args.from_filter, args.time, args.date)
            if args.json:
                print(json.dumps(arrs, indent=2, ensure_ascii=False))
            else:
                if not arrs:
                    print("No arrivals found")
                else:
                    print(f"Ankomster til {args.station}:\n")
                    for arr in arrs[:15]:
                        print(format_arrival(arr))
        
        elif args.command == "trip":
            trips = plan_trip(args.origin, args.destination, args.time, args.date)
            if args.json:
                print(json.dumps(trips, indent=2, ensure_ascii=False))
            else:
                if not trips:
                    print("No trips found")
                else:
                    print(f"Rejser fra {args.origin} til {args.destination}:\n")
                    for i, trip in enumerate(trips[:5], 1):
                        print(f"--- Mulighed {i} ---")
                        print(format_trip(trip))
                        print()
    
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
