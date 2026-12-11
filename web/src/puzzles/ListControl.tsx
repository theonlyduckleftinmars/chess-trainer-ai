import { rowLink } from "@/components/printStyles";
import { cn } from "@/lib/utils";

export function ListControl({ onShow }: { onShow: () => void }) {
  return (
    <button
      type="button"
      onClick={onShow}
      className={cn(
        rowLink,
        "@min-[356px]:absolute @min-[356px]:size-px @min-[356px]:min-h-0 @min-[356px]:overflow-hidden @min-[356px]:[clip-path:inset(50%)]",
        "@min-[356px]:focus:z-10 @min-[356px]:focus:size-auto @min-[356px]:focus:min-h-11 @min-[356px]:focus:overflow-visible @min-[356px]:focus:px-2 @min-[356px]:focus:bg-background @min-[356px]:focus:[clip-path:none]",
      )}
    >
      Choose moves from a list
    </button>
  );
}
