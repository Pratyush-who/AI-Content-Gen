import * as React from "react";
import { cn } from "@/lib/utils";

export const Input = React.forwardRef<
  HTMLInputElement,
  React.InputHTMLAttributes<HTMLInputElement>
>(({ className, ...props }, ref) => (
  <input
    ref={ref}
    className={cn(
      "h-8 w-full rounded-md border border-zinc-800 bg-[#09090b] px-2.5 text-xs text-zinc-100 placeholder:text-zinc-500 focus:border-blue-500/70 focus:outline-none focus:ring-1 focus:ring-blue-500/40",
      className
    )}
    {...props}
  />
));
Input.displayName = "Input";

export const Textarea = React.forwardRef<
  HTMLTextAreaElement,
  React.TextareaHTMLAttributes<HTMLTextAreaElement>
>(({ className, ...props }, ref) => (
  <textarea
    ref={ref}
    className={cn(
      "w-full rounded-md border border-zinc-800 bg-[#09090b] p-2.5 text-xs leading-relaxed text-zinc-100 placeholder:text-zinc-500 focus:border-blue-500/70 focus:outline-none focus:ring-1 focus:ring-blue-500/40",
      className
    )}
    {...props}
  />
));
Textarea.displayName = "Textarea";
