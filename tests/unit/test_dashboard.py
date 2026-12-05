"""Automated tests for the integrated JeepOS dashboard."""

import unittest
from datetime import datetime, timedelta, timezone

from src.display.dashboard import GraphicalDashboard
from src.display.theme import DAY, NIGHT
from src.obd.telemetry import (
    VehicleTelemetry,
    SensorReading,
    SensorStatus,
)
from src.obd.health import ConnectionState
from src.obd.sensors import SENSORS

import pygame


class TestGraphicalDashboard(unittest.TestCase):

    def setUp(self):
        pygame.font.init()

        self.dashboard = GraphicalDashboard(
            theme=NIGHT
        )

        self.target = pygame.Surface((640, 480))

        self.telemetry = VehicleTelemetry(
            timestamp=datetime.now(timezone.utc),
            vehicle_speed_mph=42,
            engine_rpm=2150,
            coolant_temp_f=192,
            battery_voltage=14.2,
            engine_load_pct=38,
            intake_temp_f=76,
            manifold_pressure_kpa=42,
            throttle_position_pct=24,
            ignition_timing_deg=12,
        )

    def tearDown(self):
        self.dashboard.fonts.clear()
        pygame.font.quit()

    def update_dashboard(
        self,
        telemetry=None,
        state=ConnectionState.CONNECTED,
    ):
        self.dashboard.update(
            telemetry if telemetry is not None
            else self.telemetry,
            dt=1 / 30,
            source="simulator",
            connection_state=state,
        )

    def test_initialization(self):
        self.assertEqual(self.dashboard.WIDTH, 640)
        self.assertEqual(self.dashboard.HEIGHT, 480)
        self.assertIs(self.dashboard.theme, NIGHT)

    def test_initial_connection_state(self):
        self.assertEqual(
            self.dashboard.connection_state,
            ConnectionState.DISCONNECTED,
        )

    def test_instrument_count(self):
        self.assertEqual(len(self.dashboard.gauges), 2)
        self.assertEqual(
            len(self.dashboard.instruments), 6
        )
        self.assertIsNotNone(self.dashboard.timing)

    def test_all_configured_sensors(self):
        names = (
            set(self.dashboard.gauges)
            | set(self.dashboard.instruments)
            | {"ignition_timing_deg"}
        )

        self.assertEqual(names, set(SENSORS))

    def test_all_telemetry_values(self):
        self.update_dashboard()

        for name, gauge in self.dashboard.gauges.items():
            self.assertEqual(
                gauge.value,
                getattr(self.telemetry, name),
            )

        for name, instrument in (
            self.dashboard.instruments.items()
        ):
            self.assertEqual(
                instrument.value,
                getattr(self.telemetry, name),
            )

        self.assertEqual(
            self.dashboard.timing.value, 12
        )

    def test_source_normalization(self):
        self.update_dashboard()

        self.assertEqual(
            self.dashboard.source, "SIMULATOR"
        )

    def test_connected_state(self):
        self.update_dashboard()

        self.assertEqual(
            self.dashboard.connection_state,
            ConnectionState.CONNECTED,
        )

    def test_fresh_telemetry(self):
        self.update_dashboard()

        for gauge in self.dashboard.gauges.values():
            self.assertEqual(
                gauge.status, SensorStatus.FRESH
            )

        for instrument in (
            self.dashboard.instruments.values()
        ):
            self.assertEqual(
                instrument.status, SensorStatus.FRESH
            )

    def test_empty_telemetry(self):
        self.update_dashboard(
            VehicleTelemetry.empty()
        )

        for gauge in self.dashboard.gauges.values():
            self.assertIsNone(gauge.value)

            self.assertEqual(
                gauge.status,
                SensorStatus.UNAVAILABLE,
            )

        for instrument in (
            self.dashboard.instruments.values()
        ):
            self.assertIsNone(instrument.value)

            self.assertEqual(
                instrument.status,
                SensorStatus.UNAVAILABLE,
            )

        self.assertIsNone(
            self.dashboard.timing.value
        )

    def test_stale_telemetry(self):
        self.telemetry.timestamp = (
            datetime.now(timezone.utc)
            - timedelta(seconds=60)
        )

        self.update_dashboard()

        for gauge in self.dashboard.gauges.values():
            self.assertEqual(
                gauge.status, SensorStatus.STALE
            )

        for instrument in (
            self.dashboard.instruments.values()
        ):
            self.assertEqual(
                instrument.status, SensorStatus.STALE
            )

    def test_individual_sensor_reading(self):
        reading = SensorReading()
        reading.update(55)

        self.telemetry.sensors[
            "vehicle_speed_mph"
        ] = reading

        self.update_dashboard()

        self.assertEqual(
            self.dashboard.gauges[
                "vehicle_speed_mph"
            ].value,
            55,
        )

    def test_individual_sensor_stale(self):
        reading = SensorReading()
        reading.update(55)

        reading.timestamp -= timedelta(seconds=60)

        self.telemetry.sensors[
            "vehicle_speed_mph"
        ] = reading

        self.update_dashboard()

        self.assertEqual(
            self.dashboard.gauges[
                "vehicle_speed_mph"
            ].status,
            SensorStatus.STALE,
        )

        self.assertEqual(
            self.dashboard.gauges[
                "engine_rpm"
            ].status,
            SensorStatus.FRESH,
        )

    def test_unsupported_sensor(self):
        self.telemetry.sensors[
            "manifold_pressure_kpa"
        ] = SensorReading(supported=False)

        self.update_dashboard()

        instrument = self.dashboard.instruments[
            "manifold_pressure_kpa"
        ]

        self.assertEqual(
            instrument.status,
            SensorStatus.UNSUPPORTED,
        )

        self.assertIsNone(instrument.value)

    def test_unavailable_sensor(self):
        self.telemetry.sensors[
            "coolant_temp_f"
        ] = SensorReading()

        self.update_dashboard()

        self.assertEqual(
            self.dashboard.instruments[
                "coolant_temp_f"
            ].status,
            SensorStatus.UNAVAILABLE,
        )

    def test_disconnected_data_is_stale(self):
        self.update_dashboard(
            state=ConnectionState.DISCONNECTED
        )

        for gauge in self.dashboard.gauges.values():
            self.assertEqual(
                gauge.status, SensorStatus.STALE
            )

    def test_reconnecting_data_is_stale(self):
        self.update_dashboard(
            state=ConnectionState.RECONNECTING
        )

        for instrument in (
            self.dashboard.instruments.values()
        ):
            self.assertEqual(
                instrument.status, SensorStatus.STALE
            )

    def test_connecting_data_is_stale(self):
        self.update_dashboard(
            state=ConnectionState.CONNECTING
        )

        self.assertEqual(
            self.dashboard.timing.status,
            SensorStatus.STALE,
        )

    def test_degraded_data_can_remain_fresh(self):
        self.update_dashboard(
            state=ConnectionState.DEGRADED
        )

        self.assertEqual(
            self.dashboard.gauges[
                "engine_rpm"
            ].status,
            SensorStatus.FRESH,
        )

    def test_adapter_only_sensor_status(self):
        self.update_dashboard(
            state=ConnectionState.ADAPTER_ONLY
        )

        self.assertEqual(
            self.dashboard.instruments[
                "battery_voltage"
            ].status,
            SensorStatus.FRESH,
        )

        self.assertEqual(
            self.dashboard.gauges[
                "engine_rpm"
            ].status,
            SensorStatus.STALE,
        )

    def test_adapter_only_unavailable_voltage(self):
        self.telemetry.sensors[
            "battery_voltage"
        ] = SensorReading()

        self.update_dashboard(
            state=ConnectionState.ADAPTER_ONLY
        )

        self.assertEqual(
            self.dashboard.instruments[
                "battery_voltage"
            ].status,
            SensorStatus.UNAVAILABLE,
        )

    def test_connection_recovery(self):
        self.update_dashboard(
            state=ConnectionState.RECONNECTING
        )

        self.update_dashboard(
            state=ConnectionState.CONNECTED
        )

        self.assertEqual(
            self.dashboard.gauges[
                "engine_rpm"
            ].status,
            SensorStatus.FRESH,
        )

    def test_connection_colors(self):
        expected = {
            ConnectionState.CONNECTED: NIGHT.success,
            ConnectionState.CONNECTING: NIGHT.muted,
            ConnectionState.ADAPTER_ONLY: NIGHT.muted,
            ConnectionState.DEGRADED: NIGHT.warning,
            ConnectionState.RECONNECTING: NIGHT.warning,
            ConnectionState.DISCONNECTED: NIGHT.danger,
        }

        for state, color in expected.items():
            with self.subTest(state=state):
                self.update_dashboard(state=state)

                self.assertEqual(
                    self.dashboard.connection_color(),
                    color,
                )

    def test_theme_propagation(self):
        self.dashboard.set_theme(DAY)

        self.assertIs(self.dashboard.theme, DAY)

        for gauge in self.dashboard.gauges.values():
            self.assertIs(gauge.theme, DAY)

        for instrument in (
            self.dashboard.instruments.values()
        ):
            self.assertIs(instrument.theme, DAY)

        self.assertIs(self.dashboard.timing.theme, DAY)

    def test_compact_gauges(self):
        for gauge in self.dashboard.gauges.values():
            self.assertTrue(gauge.compact)

    def test_compact_instruments(self):
        for instrument in (
            self.dashboard.instruments.values()
        ):
            self.assertTrue(instrument.compact)

    def test_instrument_bounds(self):
        bounds = self.target.get_rect()

        for instrument in (
            self.dashboard.instruments.values()
        ):
            self.assertTrue(
                bounds.contains(instrument.rect)
            )

        self.assertTrue(
            bounds.contains(self.dashboard.timing.rect)
        )

    def test_instruments_do_not_overlap(self):
        rectangles = [
            instrument.rect
            for instrument in
            self.dashboard.instruments.values()
        ]

        rectangles.append(self.dashboard.timing.rect)

        for index, rect in enumerate(rectangles):
            for other in rectangles[index + 1:]:
                self.assertFalse(
                    rect.colliderect(other)
                )

    def test_render_night_theme(self):
        self.update_dashboard()
        self.dashboard.draw(self.target, fps=30)

        self.assertEqual(
            tuple(self.target.get_at((0, 0)))[:3],
            NIGHT.background,
        )

    def test_render_day_theme(self):
        self.dashboard.set_theme(DAY)

        self.update_dashboard()
        self.dashboard.draw(self.target, fps=30)

        self.assertEqual(
            tuple(self.target.get_at((0, 0)))[:3],
            DAY.background,
        )

    def test_render_without_fps(self):
        self.update_dashboard()
        self.dashboard.draw(self.target)

    def test_render_empty_telemetry(self):
        self.update_dashboard(
            VehicleTelemetry.empty()
        )

        self.dashboard.draw(self.target)

    def test_render_all_connection_states(self):
        for state in ConnectionState:
            with self.subTest(state=state):
                self.update_dashboard(state=state)
                self.dashboard.draw(self.target)

    def test_warning_rendering(self):
        self.telemetry.coolant_temp_f = 235
        self.telemetry.battery_voltage = 15.2

        self.update_dashboard()
        self.dashboard.draw(self.target)

        for name in (
            "coolant_temp_f", "battery_voltage"
        ):
            self.assertEqual(
                self.dashboard.instruments[
                    name
                ].severity(),
                "warning",
            )

    def test_critical_rendering(self):
        self.telemetry.coolant_temp_f = 250

        self.update_dashboard()
        self.dashboard.draw(self.target)

        self.assertEqual(
            self.dashboard.instruments[
                "coolant_temp_f"
            ].severity(),
            "critical",
        )

    def test_scale_cache_creation(self):
        self.update_dashboard()
        self.dashboard.draw(self.target)

        for gauge in self.dashboard.gauges.values():
            self.assertIsNotNone(gauge._scale_cache)

    def test_scale_cache_is_localized(self):
        self.update_dashboard()
        self.dashboard.draw(self.target)

        for gauge in self.dashboard.gauges.values():
            expected = (gauge.radius + 6) * 2

            self.assertEqual(
                gauge._scale_cache.get_size(),
                (expected, expected),
            )

    def test_scale_cache_reuse(self):
        self.update_dashboard()
        self.dashboard.draw(self.target)

        gauge = self.dashboard.gauges[
            "vehicle_speed_mph"
        ]

        original_cache = gauge._scale_cache

        self.telemetry.vehicle_speed_mph = 75

        self.update_dashboard()
        self.dashboard.draw(self.target)

        self.assertIs(
            gauge._scale_cache,
            original_cache,
        )

    def test_scale_cache_theme_invalidation(self):
        self.update_dashboard()
        self.dashboard.draw(self.target)

        gauge = self.dashboard.gauges[
            "vehicle_speed_mph"
        ]

        original_cache = gauge._scale_cache

        self.dashboard.set_theme(DAY)
        self.dashboard.draw(self.target)

        self.assertIsNot(
            gauge._scale_cache,
            original_cache,
        )

    def test_scale_cache_target_invalidation(self):
        self.update_dashboard()
        self.dashboard.draw(self.target)

        gauge = self.dashboard.gauges[
            "vehicle_speed_mph"
        ]

        original_cache = gauge._scale_cache

        larger_target = pygame.Surface((800, 600))

        self.dashboard.draw(larger_target)

        self.assertIsNot(
            gauge._scale_cache,
            original_cache,
        )


if __name__ == "__main__":
    unittest.main()
