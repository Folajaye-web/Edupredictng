"""
Unit Tests for Centralized Numerical Grading Calculations and Services
"""

from decimal import Decimal
from django.test import TestCase

from apps.grading.services import (
    CalculationError,
    normalize_percentage,
    calculate_weighted_contribution,
    round_decimal,
    validate_scheme_weights,
    validate_ca_allocation,
    redistribute_weights_disabling_attendance,
    restore_attendance_weights,
    calculate_student_term_scores,
    ROUNDING_HALF_UP,
    ROUNDING_UP,
    ROUNDING_DOWN,
    ROUNDING_NEAREST_HALF,
)


class CalculationServicesTests(TestCase):
    """
    Test suite verifying calculation precision, boundary conditions,
    rounding rules, CA allocations, attendance redistribution, and edge cases.
    """

    def test_normalize_percentage_valid_cases(self):
        # 15 out of 20 = 75.00%
        result = normalize_percentage(Decimal('15.00'), Decimal('20.00'))
        self.assertEqual(result, Decimal('75.00'))

        # 48 out of 60 = 80.00%
        result = normalize_percentage(Decimal('48.00'), Decimal('60.00'))
        self.assertEqual(result, Decimal('80.00'))

        # 17.5 out of 20 = 87.50%
        result = normalize_percentage(Decimal('17.50'), Decimal('20.00'))
        self.assertEqual(result, Decimal('87.50'))

        # 0 out of 50 = 0.00%
        result = normalize_percentage(Decimal('0.00'), Decimal('50.00'))
        self.assertEqual(result, Decimal('0.00'))

        # None mark returns 0.00
        result = normalize_percentage(None, Decimal('50.00'))
        self.assertEqual(result, Decimal('0.00'))

        # 100 out of 100 = 100.00%
        result = normalize_percentage(Decimal('100.00'), Decimal('100.00'))
        self.assertEqual(result, Decimal('100.00'))

    def test_normalize_percentage_rejection_rules(self):
        # Maximum raw marks <= 0 must be rejected
        with self.assertRaises(CalculationError) as ctx:
            normalize_percentage(Decimal('10.00'), Decimal('0.00'))
        self.assertIn("must be greater than 0", str(ctx.exception))

        with self.assertRaises(CalculationError) as ctx:
            normalize_percentage(Decimal('10.00'), Decimal('-10.00'))
        self.assertIn("must be greater than 0", str(ctx.exception))

        # Negative raw mark must be rejected
        with self.assertRaises(CalculationError) as ctx:
            normalize_percentage(Decimal('-5.00'), Decimal('20.00'))
        self.assertIn("cannot be negative", str(ctx.exception))

        # Raw mark exceeding maximum marks must be rejected
        with self.assertRaises(CalculationError) as ctx:
            normalize_percentage(Decimal('25.00'), Decimal('20.00'))
        self.assertIn("cannot exceed maximum marks", str(ctx.exception))

    def test_calculate_weighted_contribution(self):
        # 75.00% normalized with 20.00% weight = 15.00%
        contrib = calculate_weighted_contribution(Decimal('75.00'), Decimal('20.00'))
        self.assertEqual(contrib, Decimal('15.00'))

        # 80.00% normalized with 30.00% weight = 24.00%
        contrib = calculate_weighted_contribution(Decimal('80.00'), Decimal('30.00'))
        self.assertEqual(contrib, Decimal('24.00'))

        # Negative weight must be rejected
        with self.assertRaises(CalculationError):
            calculate_weighted_contribution(Decimal('50.00'), Decimal('-10.00'))

    def test_rounding_rules(self):
        # Standard Round Half Up
        val = Decimal('74.455')
        self.assertEqual(round_decimal(val, decimal_places=2, rule=ROUNDING_HALF_UP), Decimal('74.46'))
        self.assertEqual(round_decimal(val, decimal_places=1, rule=ROUNDING_HALF_UP), Decimal('74.5'))
        self.assertEqual(round_decimal(Decimal('74.454'), decimal_places=2, rule=ROUNDING_HALF_UP), Decimal('74.45'))

        # Round Up (Ceiling)
        val_up = Decimal('74.001')
        self.assertEqual(round_decimal(val_up, decimal_places=2, rule=ROUNDING_UP), Decimal('74.01'))
        self.assertEqual(round_decimal(val_up, decimal_places=1, rule=ROUNDING_UP), Decimal('74.1'))
        self.assertEqual(round_decimal(val_up, decimal_places=0, rule=ROUNDING_UP), Decimal('75'))

        # Round Down (Floor/Truncation)
        val_down = Decimal('74.999')
        self.assertEqual(round_decimal(val_down, decimal_places=2, rule=ROUNDING_DOWN), Decimal('74.99'))
        self.assertEqual(round_decimal(val_down, decimal_places=1, rule=ROUNDING_DOWN), Decimal('74.9'))
        self.assertEqual(round_decimal(val_down, decimal_places=0, rule=ROUNDING_DOWN), Decimal('74'))

        # Round to Nearest 0.5
        self.assertEqual(round_decimal(Decimal('74.20'), decimal_places=2, rule=ROUNDING_NEAREST_HALF), Decimal('74.00'))
        self.assertEqual(round_decimal(Decimal('74.30'), decimal_places=2, rule=ROUNDING_NEAREST_HALF), Decimal('74.50'))
        self.assertEqual(round_decimal(Decimal('74.74'), decimal_places=2, rule=ROUNDING_NEAREST_HALF), Decimal('74.50'))
        self.assertEqual(round_decimal(Decimal('74.80'), decimal_places=2, rule=ROUNDING_NEAREST_HALF), Decimal('75.00'))

    def test_validate_scheme_weights_totaling_100_percent(self):
        # Valid 20% CA + 80% Exam
        comps_valid = [
            {'name': 'Continuous Assessment', 'weight_percentage': Decimal('20.00'), 'is_active': True},
            {'name': 'Final Exam', 'weight_percentage': Decimal('80.00'), 'is_active': True},
        ]
        is_valid, total, msg = validate_scheme_weights(comps_valid)
        self.assertTrue(is_valid)
        self.assertEqual(total, Decimal('100.00'))

        # Invalid weights summing to 95.00%
        comps_invalid_95 = [
            {'name': 'CA', 'weight_percentage': Decimal('25.00'), 'is_active': True},
            {'name': 'Exam', 'weight_percentage': Decimal('70.00'), 'is_active': True},
        ]
        is_valid, total, msg = validate_scheme_weights(comps_invalid_95)
        self.assertFalse(is_valid)
        self.assertEqual(total, Decimal('95.00'))

        # Invalid weights summing to 105.00%
        comps_invalid_105 = [
            {'name': 'CA', 'weight_percentage': Decimal('35.00'), 'is_active': True},
            {'name': 'Exam', 'weight_percentage': Decimal('70.00'), 'is_active': True},
        ]
        is_valid, total, msg = validate_scheme_weights(comps_invalid_105)
        self.assertFalse(is_valid)
        self.assertEqual(total, Decimal('105.00'))

    def test_validate_ca_allocation_20_and_30_percent(self):
        # Test 20% CA
        comps_ca_20 = [
            {'component_type': 'CA', 'weight_percentage': Decimal('20.00'), 'is_active': True},
            {'component_type': 'EXAM', 'weight_percentage': Decimal('80.00'), 'is_active': True},
        ]
        is_valid, ca_sum, msg = validate_ca_allocation(comps_ca_20)
        self.assertTrue(is_valid)
        self.assertEqual(ca_sum, Decimal('20.00'))

        # Test 30% CA (split into two assessments: Test 1=15%, Test 2=15%)
        comps_ca_30 = [
            {'component_type': 'CA', 'weight_percentage': Decimal('15.00'), 'is_active': True},
            {'component_type': 'CA', 'weight_percentage': Decimal('15.00'), 'is_active': True},
            {'component_type': 'EXAM', 'weight_percentage': Decimal('70.00'), 'is_active': True},
        ]
        is_valid, ca_sum, msg = validate_ca_allocation(comps_ca_30)
        self.assertTrue(is_valid)
        self.assertEqual(ca_sum, Decimal('30.00'))

        # Invalid 25% CA (when only 20% and 30% are accepted)
        comps_ca_25 = [
            {'component_type': 'CA', 'weight_percentage': Decimal('25.00'), 'is_active': True},
            {'component_type': 'EXAM', 'weight_percentage': Decimal('75.00'), 'is_active': True},
        ]
        is_valid, ca_sum, msg = validate_ca_allocation(comps_ca_25)
        self.assertFalse(is_valid)
        self.assertEqual(ca_sum, Decimal('25.00'))

    def test_attendance_disable_and_proportional_redistribution(self):
        # Initial components: CA 20%, Exam 70%, Attendance 10%
        initial_components = [
            {'name': 'Continuous Assessment', 'component_type': 'CA', 'weight_percentage': Decimal('20.00'), 'is_active': True},
            {'name': 'Final Exam', 'component_type': 'EXAM', 'weight_percentage': Decimal('70.00'), 'is_active': True},
            {'name': 'Attendance', 'component_type': 'ATTENDANCE', 'weight_percentage': Decimal('10.00'), 'is_active': True},
        ]

        # Verify initial sum is 100%
        is_valid, initial_total, _ = validate_scheme_weights(initial_components)
        self.assertTrue(is_valid)
        self.assertEqual(initial_total, Decimal('100.00'))

        # Disable attendance with proportional redistribution
        redistributed = redistribute_weights_disabling_attendance(initial_components)

        # Check attendance component is deactivated
        att_comp = next(c for c in redistributed if c['component_type'] == 'ATTENDANCE')
        self.assertFalse(att_comp['is_active'])
        self.assertEqual(att_comp['weight_percentage'], Decimal('0.00'))
        self.assertEqual(att_comp['stored_original_weight'], '10.00')

        # Check active components still sum to EXACTLY 100.00%
        is_valid, new_total, _ = validate_scheme_weights(redistributed)
        self.assertTrue(is_valid)
        self.assertEqual(new_total, Decimal('100.00'))

        # Verify mathematical proportionality:
        # Non-attendance total = 90.00
        # CA should be: 20/90 * 100 = 22.22%
        # Exam should be: 70/90 * 100 = 77.78% (or 77.78 after reconciliation)
        ca_comp = next(c for c in redistributed if c['component_type'] == 'CA')
        exam_comp = next(c for c in redistributed if c['component_type'] == 'EXAM')
        self.assertEqual(ca_comp['weight_percentage'] + exam_comp['weight_percentage'], Decimal('100.00'))
        self.assertEqual(ca_comp['weight_percentage'], Decimal('22.22'))
        self.assertEqual(exam_comp['weight_percentage'], Decimal('77.78'))

        # Now test restoring attendance
        restored = restore_attendance_weights(redistributed)
        att_restored = next(c for c in restored if c['component_type'] == 'ATTENDANCE')
        ca_restored = next(c for c in restored if c['component_type'] == 'CA')
        exam_restored = next(c for c in restored if c['component_type'] == 'EXAM')

        self.assertTrue(att_restored['is_active'])
        self.assertEqual(att_restored['weight_percentage'], Decimal('10.00'))
        self.assertEqual(ca_restored['weight_percentage'], Decimal('20.00'))
        self.assertEqual(exam_restored['weight_percentage'], Decimal('70.00'))

        is_valid, restored_total, _ = validate_scheme_weights(restored)
        self.assertTrue(is_valid)
        self.assertEqual(restored_total, Decimal('100.00'))

    def test_calculate_student_term_scores(self):
        # Grade bands setup
        grade_bands = [
            {'grade_letter': 'A1', 'min_score': Decimal('75.00'), 'max_score': Decimal('100.00'), 'grade_point': Decimal('5.0'), 'remark': 'Distinction'},
            {'grade_letter': 'B2', 'min_score': Decimal('65.00'), 'max_score': Decimal('74.99'), 'grade_point': Decimal('4.0'), 'remark': 'Very Good'},
            {'grade_letter': 'C4', 'min_score': Decimal('50.00'), 'max_score': Decimal('64.99'), 'grade_point': Decimal('3.0'), 'remark': 'Credit'},
            {'grade_letter': 'F9', 'min_score': Decimal('0.00'), 'max_score': Decimal('49.99'), 'grade_point': Decimal('0.0'), 'remark': 'Fail'},
        ]

        # Student scores:
        # CA 1 (Test): raw 18 / 20 (90%) * 15% weight = 13.50%
        # CA 2 (Assignment): raw 25 / 30 (83.33%) * 15% weight = 12.50% (83.33 * 0.15 = 12.50)
        # Final Exam: raw 72 / 100 (72%) * 70% weight = 50.40%
        assessments_data = [
            {
                'title': 'Mid-Term Test',
                'component_type': 'CA',
                'raw_mark': Decimal('18.00'),
                'max_raw_marks': Decimal('20.00'),
                'weight_percentage': Decimal('15.00'),
                'is_absent': False
            },
            {
                'title': 'Continuous Assignment',
                'component_type': 'CA',
                'raw_mark': Decimal('25.00'),
                'max_raw_marks': Decimal('30.00'),
                'weight_percentage': Decimal('15.00'),
                'is_absent': False
            },
            {
                'title': 'Terminal Exam',
                'component_type': 'EXAM',
                'raw_mark': Decimal('72.00'),
                'max_raw_marks': Decimal('100.00'),
                'weight_percentage': Decimal('70.00'),
                'is_absent': False
            },
        ]

        result = calculate_student_term_scores(assessments_data, grade_bands, decimal_places=2)

        # Expected:
        # CA1 = 13.50
        # CA2 = (25/30)*100 = 83.33% -> 83.33 * 15 / 100 = 12.50
        # CA total = 13.50 + 12.50 = 26.00
        # Exam = 72 * 70 / 100 = 50.40
        # Final = 26.00 + 50.40 = 76.40
        self.assertEqual(result['ca_total'], Decimal('26.00'))
        self.assertEqual(result['exam_total'], Decimal('50.40'))
        self.assertEqual(result['final_score'], Decimal('76.40'))
        self.assertEqual(result['grade_letter'], 'A1')
        self.assertEqual(result['grade_point'], Decimal('5.0'))
        self.assertEqual(result['remark'], 'Distinction')

    def test_student_absent_handled_safely(self):
        grade_bands = [
            {'grade_letter': 'A1', 'min_score': Decimal('75.00'), 'max_score': Decimal('100.00'), 'grade_point': Decimal('5.0'), 'remark': 'Distinction'},
            {'grade_letter': 'F9', 'min_score': Decimal('0.00'), 'max_score': Decimal('74.99'), 'grade_point': Decimal('0.0'), 'remark': 'Fail'},
        ]

        assessments_data = [
            {
                'title': 'Test 1',
                'component_type': 'CA',
                'raw_mark': Decimal('10.00'),
                'max_raw_marks': Decimal('20.00'),
                'weight_percentage': Decimal('30.00'),
                'is_absent': False
            },
            {
                'title': 'Final Exam',
                'component_type': 'EXAM',
                'raw_mark': None,
                'max_raw_marks': Decimal('100.00'),
                'weight_percentage': Decimal('70.00'),
                'is_absent': True
            },
        ]

        result = calculate_student_term_scores(assessments_data, grade_bands)
        # Test 1 = (10/20)*100 = 50% * 30% = 15.00
        # Exam absent = 0.00
        # Total = 15.00
        self.assertEqual(result['ca_total'], Decimal('15.00'))
        self.assertEqual(result['exam_total'], Decimal('0.00'))
        self.assertEqual(result['final_score'], Decimal('15.00'))
        self.assertEqual(result['grade_letter'], 'F9')
