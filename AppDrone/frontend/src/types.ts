export type Role = "admin" | "client" | "technician";
export interface User {
  id: number;
  name: string;
  email: string;
  role: Role;
  phone: string;
  specialty: string;
  active: boolean;
  activated: boolean;
}
// Entity forms share a schema-driven renderer; the API validates their distinct fields.
export interface Entity {
  id: number;
  [key: string]: any;
}
export interface Page {
  items: Entity[];
  total: number;
  page: number;
  page_size: number;
}
export type Catalog = Record<string, Entity[]>;
export interface DashboardData {
  metrics: Record<string, number>;
  severity: { severity: string; count: number }[];
  breakdown: { status: string; count: number }[];
  inspections: Entity[];
  interventions: Entity[];
  activity: Entity[];
  portfolio?: Record<string, number>;
  today: string;
  environment: string;
}
