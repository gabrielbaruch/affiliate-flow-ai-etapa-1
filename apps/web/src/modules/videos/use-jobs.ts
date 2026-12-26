import { useCallback, useEffect, useState } from "react";

import { apiSend } from "@/lib/api-client";
import type { Page } from "@/modules/products/types";

import { isActive, type VideoJob } from "./types";

const POLL_MS = 1500;

/** Lista de tarefas que se atualiza sozinha enquanto houver alguma em andamento. */
export function useJobs(query: string, initial: VideoJob[]) {
  const [jobs, setJobs] = useState(initial);
  const active = jobs.some(isActive);

  const reload = useCallback(async () => {
    const result = await apiSend<Page<VideoJob>>("GET", `/video-jobs?${query}`);
    if (result.ok) setJobs(result.data.items);
  }, [query]);

  useEffect(() => {
    if (!active) return;
    const timer = setInterval(reload, POLL_MS);
    return () => clearInterval(timer);
  }, [active, reload]);

  return { jobs, reload };
}
