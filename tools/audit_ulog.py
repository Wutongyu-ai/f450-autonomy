"""Independent audit of PX4 binary logs and Gazebo ground-truth movement."""
import csv
import json
from pathlib import Path
from pyulog import ULog

ROOT = Path(__file__).resolve().parents[1]


def audit(path, scenario):
    log = ULog(str(path))
    topics = {d.name:d.data for d in log.data_list if d.multi_id == 0}
    status = topics.get('vehicle_status', {})
    land = topics.get('vehicle_land_detected', {})
    truth = topics.get('vehicle_local_position_groundtruth', {})
    nav = [int(v) for v in status.get('nav_state', [])]
    armed = [int(v) for v in status.get('arming_state', [])]
    landed = [bool(v) for v in land.get('landed', [])]
    ranges = {k:float(max(truth[k])-min(truth[k])) for k in ('x','y','z')} if truth else {}
    checks = {
        'offboard_observed':14 in nav,
        'auto_land_observed':18 in nav,
        'armed_then_final_disarmed':2 in armed and bool(armed) and armed[-1] == 1,
        'airborne_then_final_landed':False in landed and bool(landed) and landed[-1],
        'gazebo_vertical_motion_over_2_5m':ranges.get('z', 0) > 2.5,
    }
    if scenario != 'heartbeat_loss':
        checks['gazebo_north_traversal_over_3m'] = ranges.get('x', 0) > 3
        checks['gazebo_east_traversal_over_3m'] = ranges.get('y', 0) > 3
    return {'file':path.name, 'ulog_duration_s':(log.last_timestamp-log.start_timestamp)/1e6,
            'dropout_count':len(log.dropouts), 'nav_states':sorted(set(nav)),
            'arming_states':sorted(set(armed)), 'last_arming_state':armed[-1] if armed else None,
            'last_landed':landed[-1] if landed else None, 'groundtruth_ned_span_m':ranges,
            'groundtruth_basis':'Gazebo pose converted to NED by the stock PX4 gz_bridge; no estimator alignment error inferred',
            'checks':checks, 'flight_verified':all(checks.values())}, truth


def main():
    reports, errors = {}, []
    for result_file in sorted((ROOT/'reports/sitl').glob('*/result.json')):
        folder = result_file.parent
        result = json.loads(result_file.read_text())
        entries = []
        for path in sorted((folder/'ulog').rglob('*.ulg')):
            entry, truth = audit(path, result.get('scenario'))
            entries.append(entry)
            if truth:
                with (folder/(path.stem+'-groundtruth-ned.csv')).open('w',newline='') as stream:
                    writer = csv.writer(stream)
                    writer.writerow(['px4_boot_timestamp_us','north_m','east_m','down_m'])
                    writer.writerows(zip(truth['timestamp'],truth['x'],truth['y'],truth['z']))
        expected = result['state'] in {'DONE','FAILSAFE_VERIFIED'}
        verified = bool(entries) and any(e['flight_verified'] for e in entries)
        report = {'expected_success_from_task':expected, 'binary_log_flight_verified':verified,
                  'logs':entries}
        (folder/'ulog-audit.json').write_text(json.dumps(report,indent=2))
        reports[folder.name] = report
        if expected and not verified:
            errors.append(folder.name)
    (ROOT/'reports/ulog-audit.json').write_text(json.dumps(reports,indent=2))
    print(json.dumps({'audited_runs':len(reports), 'verified_flights':sum(r['binary_log_flight_verified'] for r in reports.values()),
                      'failed_expected_runs':errors},indent=2))
    if errors:
        raise SystemExit(2)


if __name__ == '__main__':
    main()
