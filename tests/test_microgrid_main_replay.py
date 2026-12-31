"""Constructed structural fixtures; these are not competition measurements."""
import unittest
from unittest.mock import patch

import numpy as np

from src.microgrid.main_policy import residual_buffer, revision, source_view
from src.microgrid.main_run import replay, summarize_core, peak_memory
from src.microgrid.physics import replay_day
from src.microgrid.policy import midnight_plan, s3_energy_for_remaining_planning_slots
from src.microgrid.time_axis import TIME_AXIS_ID


SEED = 20260910


def fixture(days=3):
    slot = np.arange(144)
    load = 100+20*np.sin(slot/144*2*np.pi)
    pv = np.maximum(0, 160*np.sin((slot-36)/144*2*np.pi))
    prices = np.where((slot>=48)&(slot<120), 1., .4)
    dates = np.datetime_as_string(np.datetime64("2025-01-01")+np.arange(days))
    hourly = np.empty((days,4,24))
    for day in range(days):
        for release in range(4):
            hourly[day,release] = np.maximum(0.,800*np.sin((np.arange(1,25)+release*6-6)/24*2*np.pi))*(1+.2*release)
    return {"dates":dates,"load":np.tile(load,(days,1)),"pv":np.tile(pv,(days,1)),
        "pv_kw":np.tile(pv*6,(days,1)),"prices":np.tile(prices,(days,1)),
        "fixed_prices":prices,"forecast_hourly_kw":hourly,"q1_load":load,"q1_pv":pv}


class MainReplayTests(unittest.TestCase):
    def test_buffer_exact_nearest_rank_and_maturity_minimum(self):
        values = [np.full(144,x) for x in range(1,8)]
        np.testing.assert_array_equal(residual_buffer(values[:6])[0],0.)
        buffered,n = residual_buffer(values)
        self.assertEqual(n,7)
        np.testing.assert_array_equal(buffered,6.)
        np.testing.assert_array_equal(residual_buffer([np.full(144,-1.)]*7)[0],0.)
        # Older than the most recent 28 complete days cannot influence this policy.
        np.testing.assert_array_equal(residual_buffer([np.full(144,999.)]*5+[np.full(144,2.)]*28)[0],2.)

    def test_source_view_only_completed_history_and_release_anchor(self):
        data = fixture()
        view = source_view(data,1,36)
        np.testing.assert_array_equal(view["history_load"],data["load"][:1])
        np.testing.assert_array_equal(view["hourly_pv_kw"],data["forecast_hourly_kw"][1,1])
        self.assertEqual(view["previous_pv_kw"],data["pv_kw"][1,35])
        with self.assertRaises(ValueError):
            view["history_load"][0,0] = 0
        data["load"][0,0] = 9999
        self.assertNotEqual(view["history_load"][0,0],9999)

    def test_backup_threshold_updates_against_each_previous_forecast(self):
        result = revision("backup",np.array([10.,10.]),np.ones(2),np.array([3.,8.]),np.array([5.,4.]),
                          np.array([2.,3.]),np.full(3,6000.),6000.,SEED)
        np.testing.assert_array_equal(result["g"],[4.,0.])
        np.testing.assert_array_equal(result["energy"],6000.)
        self.assertFalse(result["diagnostics"]["optimization_applicable"])
        held = revision("backup",np.ones(2)*10,np.ones(2),np.array([3.,8.]),np.array([5.,4.]),
                        np.array([2.,3.]),np.full(3,6000.),6000.,SEED,threshold=3.)
        np.testing.assert_array_equal(held["g"],[2.,0.])

    def test_q2_has_no_s3_dependency_and_buffers_only_original_mature_errors(self):
        data=fixture(9)
        del data["forecast_hourly_kw"]
        del data["pv_kw"]
        data["load"]+=np.arange(9)[:,None]*10
        arrays,versions,_=replay(data,"Q2","backup",SEED)
        self.assertEqual([v["diagnostics"]["residual_samples"] for v in versions],[0,0,1,2,3,4,5,6,7])
        residual=data["load"][1:8]-data["pv"][1:8]-(arrays["load_hat_initial"][1:8]-arrays["pv_hat_initial"][1:8])
        expected=np.maximum(0.,np.sort(residual,axis=0)[5])
        np.testing.assert_array_equal(arrays["buffer_kwh"][8],expected)
        self.assertTrue(np.any(expected>0))

    def test_extended_baseline_matches_reviewed_policy_controller(self):
        data=fixture(2)
        for scenario in ("Q2","Q3","Q4.2","Q4.3"):
            arrays,versions,_=replay(data,scenario,"baseline",SEED)
            energy=6000.
            for day in range(2):
                histories=[data[k][max(0,day-7):day] for k in ("load","pv")]
                histories.append(data["prices"][:day] if scenario.startswith("Q4") else np.tile(data["fixed_prices"],(day,1)))
                has_pv=scenario in {"Q3","Q4.3"}
                plan=midnight_plan(scenario,*histories,data["forecast_hourly_kw"][day,0] if has_pv else None,
                    float(data["pv_kw"][day-1,-1]) if day and has_pv else None,energy,data["fixed_prices"],SEED)
                price=data["prices"][day] if scenario.startswith("Q4") else data["fixed_prices"]
                expected=replay_day(data["load"][day],data["pv"][day],price,plan["g"],plan["energy"],energy,has_pv)
                for key in ("g","u","c","b","w","energy"):
                    np.testing.assert_array_equal(arrays[key][day],expected[key])
                energy=expected["energy"][-1]
            self.assertEqual(len(versions),2)
            np.testing.assert_array_equal(arrays["adjustment_up"],0.)
            self.assertTrue(summarize_core(arrays)["physical_pass"])

    def test_revision_ledger_and_delivered_slots_are_immutable(self):
        data=fixture(2)
        for candidate in ("main","backup"):
            arrays,versions,_=replay(data,"Q3",candidate,SEED,start_day=1)
            self.assertEqual([v["issue_slot"] for v in versions],[0,36,72,108])
            up,down=np.zeros(144),np.zeros(144)
            for version in versions[1:]:
                slot=version["issue_slot"]
                np.testing.assert_array_equal(version["old_g"][:slot],version["new_g"][:slot])
                delta=np.array(version["new_g"])-np.array(version["old_g"])
                up+=np.maximum(delta,0)
                down+=np.maximum(-delta,0)
            np.testing.assert_allclose(arrays["g"][0],arrays["g_initial"][0]+up-down,atol=1e-10)
            expected=data["fixed_prices"]*arrays["g"][0]+.5*data["fixed_prices"]*(up+down)
            np.testing.assert_allclose(arrays["ordinary_cost"][0],expected,atol=1e-10)
            self.assertTrue(summarize_core(arrays)["physical_pass"])
            self.assertTrue(summarize_core(arrays)["ledger_pass"])
            if candidate=="backup":
                np.testing.assert_array_equal(arrays["executed_target_energy_end"][0],versions[0]["energy"][1:])
                self.assertEqual(versions[1]["planning_validation_scope"],"controller_targets_only")

    def test_future_actuals_and_later_releases_do_not_change_prefix(self):
        data=fixture(2)
        arrays,versions,_=replay(data,"Q4.3","main",SEED,start_day=1)
        changed={k:v.copy() for k,v in data.items()}
        for key in ("load","pv","pv_kw","prices"):
            changed[key][1,36:]=changed[key][1,36:]*1.4+1
        changed["forecast_hourly_kw"][1,2:]+=1000
        other,other_versions,_=replay(changed,"Q4.3","main",SEED,start_day=1)
        for key in ("g","u","c","b","w","executed_target_energy_end"):
            np.testing.assert_array_equal(arrays[key][:,:36],other[key][:,:36])
        np.testing.assert_array_equal(arrays["energy"][:,:37],other["energy"][:,:37])
        for before,after in zip(versions[:2],other_versions[:2]):
            for key in ("new_g","g","c","b","w","energy","load_hat","pv_hat","price_hat"):
                np.testing.assert_array_equal(before[key],after[key])

    def test_update_subset_gates_purchase_and_targets_and_cold_day(self):
        data=fixture(2)
        without,versions,_=replay(data,"Q3","main",SEED,allowed_updates=())
        baseline,_,_=replay(data,"Q3","baseline",SEED)
        self.assertEqual(len(versions),2)
        for key in ("g","u","c","b","w","energy","target_energy"):
            np.testing.assert_array_equal(without[key],baseline[key])
        _,one,_=replay(data,"Q3","backup",SEED,allowed_updates=(12,))
        self.assertEqual([(v["day_index"],v["issue_slot"]) for v in one],[(0,0),(1,0),(1,72)])

    def test_explicit_inventory_branch_preserves_continuity_accounting(self):
        data=fixture(33)
        arrays,_,_=replay(data,"Q2","baseline",SEED,inventory_reset_feb=6000,start_day=30,initial_energy=7000)
        np.testing.assert_array_equal(arrays["inventory_reset_kwh"],[0.,-1000.,0.])
        result=summarize_core(arrays)
        self.assertTrue(result["physical_pass"])
        self.assertTrue(result["inventory_intervention_is_diagnostic_not_purchase"])
        self.assertEqual(result["inventory_intervention_events"],1)

    def test_q1_never_creates_emergency_and_rejects_unusable_fallback(self):
        data=fixture(1)
        arrays,_,_=replay(data,"Q1","main",SEED)
        np.testing.assert_array_equal(arrays["u"],0.)
        self.assertAlmostEqual(arrays["energy"][0,-1],6000.,places=5)
        self.assertTrue(summarize_core(arrays)["physical_pass"])
        fallback={"g":np.maximum(data["q1_load"]-data["q1_pv"],0),"energy":np.full(145,6000.),
                  "diagnostics":{"result_usable":False,"policy_status":"Q1_OPTIMIZATION_UNAVAILABLE"}}
        with patch("src.microgrid.main_run.plan_day",return_value=fallback):
            with self.assertRaisesRegex(RuntimeError,"Q1 optimization unavailable"):
                replay(data,"Q1","main",SEED)

    def test_os_peak_memory_is_measured(self):
        self.assertGreater(peak_memory()["peak_memory_bytes"],0)

    def test_planning_row_midnight_plan_does_not_use_0010_actual(self):
        data = fixture(2)
        arrays, versions, _ = replay(
            data, "Q2", "main", SEED, time_axis=TIME_AXIS_ID,
        )
        self.assertEqual(versions[0]["issued_at"], "2025-01-01T00:00:00")
        self.assertEqual(versions[1]["issued_at"], "2025-01-02T00:00:00")
        self.assertAlmostEqual(versions[0]["actual_energy_at_issue"], 6000.0)
        changed = {key: (value.copy() if hasattr(value, "copy") else value) for key, value in data.items()}
        changed["load"][1, 0] = changed["load"][1, 0] * 4 + 50
        changed["pv"][1, 0] = changed["pv"][1, 0] * 4 + 50
        other, other_versions, _ = replay(
            changed, "Q2", "main", SEED, time_axis=TIME_AXIS_ID,
        )
        np.testing.assert_array_equal(arrays["g_initial"][1], other["g_initial"][1])
        np.testing.assert_array_equal(versions[1]["new_g"], other_versions[1]["new_g"])

    def test_q3_planning_row_updates_at_0600_not_0610(self):
        data = fixture(2)
        _, versions, _ = replay(
            data, "Q3", "main", SEED, time_axis=TIME_AXIS_ID,
        )
        slots = [v["issue_slot"] for v in versions]
        self.assertEqual(slots[:4], [0, 35, 71, 107])
        self.assertEqual(versions[1]["issued_at"], "2025-01-01T06:00:00")
        view = source_view(data, 1, 35, time_axis=TIME_AXIS_ID)
        self.assertEqual(view["issue_clock"], "T06:00:00")
        np.testing.assert_array_equal(view["hourly_pv_kw"], data["forecast_hourly_kw"][1, 1])
        self.assertEqual(view["previous_pv_kw"], data["pv_kw"][1, 34])
        with self.assertRaises(ValueError):
            source_view(data, 1, 36, time_axis=TIME_AXIS_ID)
        midnight = source_view(data, 1, 0, time_axis=TIME_AXIS_ID)
        self.assertEqual(midnight["previous_pv_kw"], data["pv_kw"][0, 142])
        self.assertEqual(midnight["issue_clock"], "T00:00:00")

    def test_s3_planning_row_midnight_drops_bootstrap_interval(self):
        hourly = np.full(24, 12.0)
        civil = s3_energy_for_remaining_planning_slots(hourly, 12.0, 0, "civil_midnight")
        planning = s3_energy_for_remaining_planning_slots(hourly, 12.0, 0, TIME_AXIS_ID)
        np.testing.assert_allclose(civil, 2.0)
        np.testing.assert_allclose(planning[:-1], civil[1:])
        self.assertAlmostEqual(planning[-1], 2.0)


if __name__=="__main__":
    unittest.main()
