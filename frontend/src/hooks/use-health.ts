"use client";

import { useEffect, useState } from "react";

import { fetchDatabaseHealth, fetchLiveHealth } from "@/lib/api";
import type {
  DatabaseHealthResponse,
  LiveHealthResponse,
} from "@/types/health";

type HealthState = {
  live: LiveHealthResponse | null;
  database: DatabaseHealthResponse | null;
  loading: boolean;
  error: string | null;
};

export function useHealth(): HealthState {
  const [state, setState] = useState<HealthState>({
    live: null,
    database: null,
    loading: true,
    error: null,
  });

  useEffect(() => {
    let active = true;
    Promise.all([fetchLiveHealth(), fetchDatabaseHealth()])
      .then(([live, database]) => {
        if (active) {
          setState({ live, database, loading: false, error: null });
        }
      })
      .catch((error: unknown) => {
        if (active) {
          setState({
            live: null,
            database: null,
            loading: false,
            error:
              error instanceof Error
                ? error.message
                : "Unable to reach the backend.",
          });
        }
      });
    return () => {
      active = false;
    };
  }, []);

  return state;
}
