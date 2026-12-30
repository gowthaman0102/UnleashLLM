export type ProjectStatus = "active" | "on_hold" | "completed" | "cancelled";

export type Project = {
  id: string;
  name: string;
  project_type: string;
  proponent: string;
  location: string;
  state: string | null;
  district: string | null;
  latitude: string | null;
  longitude: string | null;
  description: string | null;
  status: ProjectStatus;
  created_by_id: string | null;
  created_at: string;
  updated_at: string;
};

export type ProjectCreate = {
  name: string;
  project_type: string;
  proponent: string;
  location: string;
  state?: string | null;
  district?: string | null;
  latitude?: number | null;
  longitude?: number | null;
  description?: string | null;
  status?: ProjectStatus;
};

export type ProjectUpdate = Partial<ProjectCreate>;
