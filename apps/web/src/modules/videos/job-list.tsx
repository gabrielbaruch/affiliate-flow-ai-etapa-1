"use client";

import { JobItem } from "./job-item";
import type { VideoJob } from "./types";
import { useJobs } from "./use-jobs";

export function JobList({ query, initialJobs }: { query: string; initialJobs: VideoJob[] }) {
  const { jobs, reload } = useJobs(query, initialJobs);
  if (jobs.length === 0) return <p>Nenhuma tarefa encontrada.</p>;
  return (
    <ol className="history">
      {jobs.map((job) => (
        <JobItem key={job.id} job={job} onChange={reload} showVideo />
      ))}
    </ol>
  );
}
