import { Video } from "lucide-react";
import Image from "next/image";
import { DishArt } from "@/components/illustrations/dish-art";
import { photoFor } from "@/lib/photos";
import { cn } from "@/lib/utils";

/** Licensed photograph where we have an accurate one, original illustration otherwise. Parent sets the size. */
export function Cover({ art, title, className, sizes = "(min-width: 1024px) 33vw, 100vw", priority = false }: {
  art: string;
  title: string;
  className?: string;
  sizes?: string;
  priority?: boolean;
}) {
  const photo = photoFor(art);
  if (art === "draft") {
    return (
      <div role={title ? "img" : undefined} aria-label={title || undefined} className="grid h-full w-full place-items-center bg-sand text-maroon">
        <Video className="size-1/4 max-h-16 max-w-16" aria-hidden="true" />
      </div>
    );
  }
  return (
    <div className="relative h-full w-full overflow-hidden bg-sand">
      {photo ? (
        <Image src={photo.src} alt={title} fill sizes={sizes} preload={priority} className={cn("object-cover", className)} />
      ) : (
        <DishArt art={art} className={className} />
      )}
    </div>
  );
}
