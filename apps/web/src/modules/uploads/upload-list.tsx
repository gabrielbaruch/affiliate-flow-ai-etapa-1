import { formatDateTime, formatSize } from "@/lib/format";
import { NETWORK_LABELS } from "@/modules/posts/types";
import Link from "@/modules/shell/link";

import { postStatus, type Upload, uploadStatus } from "./types";

export function UploadList({ uploads }: { uploads: Upload[] }) {
  return (
    <ul className="rows">
      {uploads.map((upload) => (
        <li key={upload.id}>
          <div>
            <Link href={`/publicar/${upload.id}`}>{upload.title}</Link>
            <p className={upload.status === "failed" ? "form-error" : undefined}>
              {uploadStatus(upload)}
              {upload.product && `. Produto: ${upload.product.name}`}
            </p>
            {upload.posts.map((post) => (
              <p key={post.id}>
                {NETWORK_LABELS[post.network]}: {postStatus(post)}
              </p>
            ))}
            <p className="muted">
              {formatDateTime(upload.created_at)}, {formatSize(upload.size_bytes)}
            </p>
          </div>
        </li>
      ))}
    </ul>
  );
}
