import { useEffect, useState } from "react";
import { fetchAuthorizedImageUrl } from "../services/memories";
import { fetchAuthorizedPathBlobUrl } from "../services/people";

interface AuthorizedImageProps {
  patientId: string;
  memoryId: string | null;
  imageId: string;
  alt: string;
  className?: string;
  directApiPath?: string;
}

export function AuthorizedImage({
  patientId,
  memoryId,
  imageId,
  alt,
  className = "h-40 w-full rounded-xl object-cover",
  directApiPath,
}: AuthorizedImageProps) {
  const [src, setSrc] = useState<string | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let active = true;
    let objectUrl: string | null = null;

    const loader = directApiPath
      ? fetchAuthorizedPathBlobUrl(directApiPath)
      : fetchAuthorizedImageUrl(patientId, memoryId, imageId);

    loader
      .then((url) => {
        if (!active) {
          URL.revokeObjectURL(url);
          return;
        }
        objectUrl = url;
        setSrc(url);
      })
      .catch(() => {
        if (active) setFailed(true);
      });

    return () => {
      active = false;
      if (objectUrl) {
        URL.revokeObjectURL(objectUrl);
      }
    };
  }, [patientId, memoryId, imageId, directApiPath]);

  if (failed) {
    return (
      <div className="flex h-40 w-full items-center justify-center rounded-xl border border-navy-700 bg-navy-900 text-xs text-slate-400">
        Image unavailable
      </div>
    );
  }

  if (!src) {
    return (
      <div
        role="img"
        aria-label={alt}
        className="flex h-40 w-full animate-pulse items-center justify-center rounded-xl border border-navy-700 bg-navy-900 text-xs text-slate-400"
      >
        Loading image...
      </div>
    );
  }

  return <img src={src} alt={alt} className={className} />;
}
