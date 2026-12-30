export type HealthApplication = {
  name: string;
  version: string;
  environment: string;
};

export type LiveHealthResponse = {
  status: "ok";
  application: HealthApplication;
};

export type DatabaseHealthResponse = {
  status: "healthy" | "degraded";
  application: HealthApplication;
  database: {
    status: "healthy" | "unhealthy";
    backend: "postgresql";
    connection_tested: boolean;
    detail: string;
  };
};
