import React from "react";
import vemuLogoUrl from "../assets/vemu-logo.png";

export const VemuLogo: React.FC<{ className?: string; alt?: string }> = ({
  className = "h-10 w-auto",
  alt = "VEMU Institute of Technology, P.Kothakota — Estd. 2008"
}) => (
  <img
    src={vemuLogoUrl}
    alt={alt}
    width={333}
    height={378}
    className={`${className} shrink-0 object-contain`}
    draggable={false}
  />
);
