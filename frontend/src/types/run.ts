export type Diagnosis = {
  root_cause: string;
  explanation: string;
  fix: string;
  kubectl_command: string;
  confidence: number;
  confidence_reason: string;
  prevention: string;
};

export type Run = {
  id: string;
  user_id: string;
  created_at: string;
  namespace: string;
  stage: number;
  status: string;
  root_cause: string | null;
  confidence: number | null;
  diagnosis: Diagnosis | null;
};
