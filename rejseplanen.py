#!/usr/bin/env python3
"""Rejseplanen CLI - Danish public transport departures, arrivals, and trip planning.

Uses the Rejseplanen API 2.0 (HAFAS mgate format).
"""

import argparse
import json
import sys
from datetime import datetime
from urllib.request import urlopen, Request
from urllib.parse import urlencode

API_URL = "https://rejseplanen.dk/bin/iphone.exe"
HEADERS = {
    "Content-Type": "application/json",
    "User-Agent": "Clawdbot-Rejseplanen/1.0",
    "Origin": "https://rejseplanen.dk",
    "Accept": "application/json"
}

def api_request(method: str, req: dict) -> dict:
    """Make a request to the Rejseplanen HAFAS API."""
    payload = {
        "svcReqL": [{
            "meth": method,
            "req": req
        }],
        "client": {"type": "WEB", "id": "REJSEPLANEN", "v": "10000", "name": "webapp"},
        "ver": "1.57",
        "lang": "dan",
        "auth": {"type": "AID", "aid": "irj4CERnavj9fBHH"}
    }
    
    data = json.dumps(payload).encode("utf-8")
    request = Request(API_URL, data=data, headers=HEADERS, method="POST")
    
    with urlopen(request, timeout=15) as resp:
        result = json.loads(resp.read().decode("utf-8"))
        
    if "svcResL" in result and len(result["svcResL"]) > 0:
        svc_res = result["svcResL"][0]
        if svc_res.get("err") != "OK" and svc_res.get("err"):
            raise Exception(f"API Error: {svc_res.get('errTxt', svc_res.get('err'))}")
        return svc_res.get("res", {})
    return {}

def search_location(query: str) -> list:
    """Search for stations/locations."""
    req = {
        "input": {"loc": {"name": f"{query}?", "type": "ALL"}, "maxLoc": 15, "field": "S"}
    }
    result = api_request("LocMatch", req)
    
    matches = result.get("match", {}).get("locL", [])
    return matches

def get_station_id(name: str) -> tuple:
    """Get station info from name. Returns (extId, lid, name)."""
    stops = search_location(name)
    if stops:
        stop = stops[0]
        return (stop.get("extId"), stop.get("lid"), stop.get("name"))
    return (None, None, None)

def get_departures(station: str, trains_only: bool = False, buses_only: bool = False,
                   to_filter: str | None = None, time_str: str | None = None, 
                   date_str: str | None = None) -> list:
    """Get departures from a station."""
    ext_id, lid, station_name = get_station_id(station)
    if not ext_id and not lid:
        print(f"Station not found: {station}", file=sys.stderr)
        return []
    
    now = datetime.now()
    date = date_str or now.strftime("%Y%m%d")
    time = (time_str.replace(":", "") if time_str else now.strftime("%H%M%S"))
    if len(time) == 4:
        time += "00"
    
    # Filter products: trains (1+2+4+8+16) or buses (32) or all
    products = 4095  # all
    if trains_only:
        products = 1 + 2 + 4 + 8 + 16 + 128  # ICE, IC, IR, RE, S, U
    elif buses_only:
        products = 32  # Bus
    
    req = {
        "stbLoc": {"extId": ext_id} if ext_id else {"lid": lid},
        "type": "DEP",
        "date": date.replace("-", ""),
        "time": time,
        "maxJny": 30,
        "jnyFltrL": [{"type": "PROD", "mode": "INC", "value": str(products)}]
    }
    
    result = api_request("StationBoard", req)
    
    # Parse common data
    common = result.get("common", {})
    prod_list = common.get("prodL", [])
    loc_list = common.get("locL", [])
    
    journeys = result.get("jnyL", [])
    departures = []
    
    for jny in journeys:
        stb_stop = jny.get("stbStop", {})
        prod_idx = jny.get("prodX", 0)
        prod = prod_list[prod_idx] if prod_idx < len(prod_list) else {}
        
        dep_time = stb_stop.get("dTimeS", "")[:4]  # HHMM
        dep_time_rt = stb_stop.get("dTimeR", "")[:4] if stb_stop.get("dTimeR") else None
        platform = stb_stop.get("dPlatfS") or stb_stop.get("dPlatfR")
        
        direction = jny.get("dirTxt", "")
        product_name = prod.get("name", "")
        product_cls = prod.get("cls", 0)
        
        # Format time
        time_fmt = f"{dep_time[:2]}:{dep_time[2:]}" if len(dep_time) >= 4 else dep_time
        time_rt_fmt = f"{dep_time_rt[:2]}:{dep_time_rt[2:]}" if dep_time_rt and len(dep_time_rt) >= 4 else None
        
        departures.append({
            "time": time_fmt,
            "rtTime": time_rt_fmt,
            "name": product_name,
            "direction": direction,
            "track": platform,
            "type": product_cls,
            "cancelled": stb_stop.get("dCncl", False)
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
    ext_id, lid, station_name = get_station_id(station)
    if not ext_id and not lid:
        print(f"Station not found: {station}", file=sys.stderr)
        return []
    
    now = datetime.now()
    date = date_str or now.strftime("%Y%m%d")
    time = (time_str.replace(":", "") if time_str else now.strftime("%H%M%S"))
    if len(time) == 4:
        time += "00"
    
    products = 4095
    if trains_only:
        products = 1 + 2 + 4 + 8 + 16 + 128
    elif buses_only:
        products = 32
    
    req = {
        "stbLoc": {"extId": ext_id} if ext_id else {"lid": lid},
        "type": "ARR",
        "date": date.replace("-", ""),
        "time": time,
        "maxJny": 30,
        "jnyFltrL": [{"type": "PROD", "mode": "INC", "value": str(products)}]
    }
    
    result = api_request("StationBoard", req)
    
    common = result.get("common", {})
    prod_list = common.get("prodL", [])
    
    journeys = result.get("jnyL", [])
    arrivals = []
    
    for jny in journeys:
        stb_stop = jny.get("stbStop", {})
        prod_idx = jny.get("prodX", 0)
        prod = prod_list[prod_idx] if prod_idx < len(prod_list) else {}
        
        arr_time = stb_stop.get("aTimeS", "")[:4]
        arr_time_rt = stb_stop.get("aTimeR", "")[:4] if stb_stop.get("aTimeR") else None
        platform = stb_stop.get("aPlatfS") or stb_stop.get("aPlatfR")
        
        direction = jny.get("dirTxt", "")
        product_name = prod.get("name", "")
        
        time_fmt = f"{arr_time[:2]}:{arr_time[2:]}" if len(arr_time) >= 4 else arr_time
        time_rt_fmt = f"{arr_time_rt[:2]}:{arr_time_rt[2:]}" if arr_time_rt and len(arr_time_rt) >= 4 else None
        
        arrivals.append({
            "time": time_fmt,
            "rtTime": time_rt_fmt,
            "name": product_name,
            "origin": direction,
            "track": platform,
            "cancelled": stb_stop.get("aCncl", False)
        })
    
    if from_filter:
        from_lower = from_filter.lower()
        arrivals = [a for a in arrivals if from_lower in a.get("origin", "").lower()]
    
    return arrivals

def plan_trip(origin: str, destination: str, time_str: str | None = None, 
              date_str: str | None = None) -> list:
    """Plan a trip between two stations."""
    orig_ext, orig_lid, orig_name = get_station_id(origin)
    dest_ext, dest_lid, dest_name = get_station_id(destination)
    
    if not orig_ext and not orig_lid:
        print(f"Origin not found: {origin}", file=sys.stderr)
        return []
    if not dest_ext and not dest_lid:
        print(f"Destination not found: {destination}", file=sys.stderr)
        return []
    
    now = datetime.now()
    date = date_str or now.strftime("%Y%m%d")
    time = (time_str.replace(":", "") if time_str else now.strftime("%H%M%S"))
    if len(time) == 4:
        time += "00"
    
    req = {
        "depLocL": [{"extId": orig_ext} if orig_ext else {"lid": orig_lid}],
        "arrLocL": [{"extId": dest_ext} if dest_ext else {"lid": dest_lid}],
        "outDate": date.replace("-", ""),
        "outTime": time,
        "numF": 5,
        "getPasslist": True,
        "getPolyline": False,
        "jnyFltrL": [{"type": "PROD", "mode": "INC", "value": "4095"}]
    }
    
    result = api_request("TripSearch", req)
    
    common = result.get("common", {})
    prod_list = common.get("prodL", [])
    loc_list = common.get("locL", [])
    
    out_con_list = result.get("outConL", [])
    trips = []
    
    for con in out_con_list:
        sec_list = con.get("secL", [])
        legs = []
        
        for sec in sec_list:
            sec_type = sec.get("type", "")
            dep = sec.get("dep", {})
            arr = sec.get("arr", {})
            
            dep_loc_idx = dep.get("locX", 0)
            arr_loc_idx = arr.get("locX", 0)
            
            dep_loc = loc_list[dep_loc_idx] if dep_loc_idx < len(loc_list) else {}
            arr_loc = loc_list[arr_loc_idx] if arr_loc_idx < len(loc_list) else {}
            
            leg = {
                "type": sec_type,
                "Origin": {"name": dep_loc.get("name", "?"), "time": dep.get("dTimeS", "")[:4]},
                "Destination": {"name": arr_loc.get("name", "?"), "time": arr.get("aTimeS", "")[:4]},
            }
            
            if sec_type == "JNY":
                jny = sec.get("jny", {})
                prod_idx = jny.get("prodX", 0)
                prod = prod_list[prod_idx] if prod_idx < len(prod_list) else {}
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
    
    delay = ""
    if rt_time and rt_time != time:
        delay = f" → {rt_time}"
    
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
    
    delay = ""
    if rt_time and rt_time != time:
        delay = f" → {rt_time}"
    
    track_str = f" [Spor {track}]" if track else ""
    cancel_str = " ❌ AFLYST" if cancelled else ""
    return f"{time}{delay} | {name} fra {origin}{track_str}{cancel_str}"

def format_trip(trip: dict) -> str:
    """Format a trip for display."""
    legs = trip.get("Leg", [])
    if isinstance(legs, dict):
        legs = [legs]
    
    if not legs:
        return "No legs found"
    
    first_leg = legs[0]
    last_leg = legs[-1]
    
    origin = first_leg.get("Origin", {}).get("name", "?")
    origin_time = first_leg.get("Origin", {}).get("time", "")
    dest = last_leg.get("Destination", {}).get("name", "?")
    dest_time = last_leg.get("Destination", {}).get("time", "")
    
    # Format times
    origin_time_fmt = f"{origin_time[:2]}:{origin_time[2:]}" if len(origin_time) >= 4 else origin_time
    dest_time_fmt = f"{dest_time[:2]}:{dest_time[2:]}" if len(dest_time) >= 4 else dest_time
    
    changes = sum(1 for leg in legs if leg.get("type") == "JNY") - 1
    if changes < 0:
        changes = 0
    
    lines = []
    lines.append(f"🚂 {origin_time_fmt} {origin} → {dest_time_fmt} {dest}")
    lines.append(f"   {changes} skift")
    
    for leg in legs:
        leg_type = leg.get("type", "")
        leg_name = leg.get("name", "")
        leg_origin = leg.get("Origin", {}).get("name", "?")
        leg_origin_time = leg.get("Origin", {}).get("time", "")
        leg_dest = leg.get("Destination", {}).get("name", "?")
        leg_dest_time = leg.get("Destination", {}).get("time", "")
        
        # Format times
        lot = f"{leg_origin_time[:2]}:{leg_origin_time[2:]}" if len(leg_origin_time) >= 4 else leg_origin_time
        ldt = f"{leg_dest_time[:2]}:{leg_dest_time[2:]}" if len(leg_dest_time) >= 4 else leg_dest_time
        
        if leg_type == "WALK":
            lines.append(f"   🚶 Gå til {leg_dest}")
        elif leg_type == "JNY":
            lines.append(f"   • {lot} {leg_name}: {leg_origin} → {ldt} {leg_dest}")
    
    return "\n".join(lines)

def main():
    parser = argparse.ArgumentParser(description="Rejseplanen CLI - Danish public transport")
    subparsers = parser.add_subparsers(dest="command", help="Command")
    
    # Search command
    search_p = subparsers.add_parser("search", help="Search for stations")
    search_p.add_argument("query", help="Station name to search")
    search_p.add_argument("--json", action="store_true", help="JSON output")
    
    # Departures command
    dep_p = subparsers.add_parser("departures", help="Get departures from station")
    dep_p.add_argument("station", help="Station name")
    dep_p.add_argument("--trains", action="store_true", help="Trains only")
    dep_p.add_argument("--buses", action="store_true", help="Buses only")
    dep_p.add_argument("--to", dest="to_filter", help="Filter by destination")
    dep_p.add_argument("--time", help="Time (HH:MM)")
    dep_p.add_argument("--date", help="Date (YYYY-MM-DD)")
    dep_p.add_argument("--json", action="store_true", help="JSON output")
    
    # Arrivals command
    arr_p = subparsers.add_parser("arrivals", help="Get arrivals at station")
    arr_p.add_argument("station", help="Station name")
    arr_p.add_argument("--trains", action="store_true", help="Trains only")
    arr_p.add_argument("--buses", action="store_true", help="Buses only")
    arr_p.add_argument("--from", dest="from_filter", help="Filter by origin")
    arr_p.add_argument("--time", help="Time (HH:MM)")
    arr_p.add_argument("--date", help="Date (YYYY-MM-DD)")
    arr_p.add_argument("--json", action="store_true", help="JSON output")
    
    # Trip command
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
                        ext_id = stop.get("extId", "")
                        name = stop.get("name", "")
                        print(f"• {name} (ID: {ext_id})")
        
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
