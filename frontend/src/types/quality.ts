
export type InspectionStatus =
  | 'IN_PROGRESS'
  | 'PASSED'
  | 'FAILED'
  | 'CANCELLED'

export type MeasurementResult = 'PASS' | 'FAIL'

export type RequirementScope = 'INTERNAL' | 'CUSTOMER'

export interface Sample {
  sample_number: string
  sample_identifier: string | null
  sample_sequence: number
  status: InspectionStatus
  sampled_at: string
  completed_at: string | null
  inspection_plan_snapshot: Record<string, unknown>
  customer_requirement_snapshot: Record<string, unknown> | null
}

export interface Batch {
  batch_number: string
  status: string
  production_started_at: string | null
  production_completed_at: string | null
  formula_version_code: string
  formula_snapshot: Record<string, unknown>
  packaging_configuration_code: string
  packaging_configuration_snapshot: Record<string, unknown>
  produced_quantity: number | null
  unit_of_measure_code: string | null
}

export interface Product {
  product_code: string
  product_name: string
  product_type_code: string
}

export interface Facility {
  facility_code: string
  facility_name: string
}

export interface InspectionPlan {
  plan_code: string
  plan_version_code: string
  status: string
  effective_from: string | null
  effective_to: string | null
}

export interface Measurement {
  measurement_sequence: number
  measurement_code: string
  measurement_name: string
  requirement_scope_code: RequirementScope
  test_method_code: string | null
  numeric_value: number | null
  text_value: string | null
  unit_of_measure_code: string | null
  result_code: MeasurementResult
  measured_at: string
  requirement_snapshot: Record<string, unknown>
}

export interface Nonconformance {
  nonconformance_number: string
  status: string
  reason_code: string
  severity_code: string
  description: string
  detected_at: string
  failure_evidence_snapshot: Record<string, unknown>
}

export interface QualityHold {
  hold_number: string
  status: string
  hold_reason_code: string
  hold_description: string
  placed_at: string
  released_at: string | null
  release_reason: string | null
}

export interface Disposition {
  disposition_code: string
  status: string
  rationale: string
  evidence_snapshot: Record<string, unknown>
  proposed_at: string
  decided_at: string | null
}

export interface ApprovalRequest {
  request_code: string
  status: string
  request_reason: string
  submitted_at: string
  completed_at: string | null
}

export interface ApprovalAssignment {
  status: string
  assignment_order: number
  assigned_at: string
  completed_at: string | null
}

export interface QualitySampleInvestigation {
  sample: Sample
  batch: Batch
  product: Product
  facility: Facility
  inspection_plan: InspectionPlan
  measurements: Measurement[]
  nonconformance: Nonconformance | null
  quality_hold: QualityHold | null
  dispositions: Disposition[]
  approval_requests: ApprovalRequest[]
  approval_assignments: ApprovalAssignment[]
  evidence_gaps: string[]
}
