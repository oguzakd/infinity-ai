import 'package:flutter_test/flutter_test.dart';
import 'package:infinity_ai/features/dashboard/dashboard_screen.dart';

void main() {
  test('dashboard metrics count returned rows instead of rendering them', () {
    expect(
        dashboardMetricCount({
          'opportunities': [
            {'id': '1'},
            {'id': '2'},
          ],
        }, 'opportunities'),
        '2');
    expect(dashboardMetricCount({'count': 4}, 'tasks'), '4');
    expect(dashboardMetricCount({'items': []}, 'items'), '0');
    expect(dashboardMetricCount(null, 'items'), '—');
  });
}
