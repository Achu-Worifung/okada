"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { appScreens, PhoneFrame, type ScreenId } from "@/components/app-screens";
import { Icon } from "@/components/icons";
import { SectionHeading } from "@/components/section-heading";
import { screens } from "@/content/site";

/**
 * Screenshot carousel.
 *
 * A native scroll-snap rail — so touch, trackpad, keyboard arrows and a
 * screen-reader's own navigation all work without any of it being reimplemented
 * in JS. The buttons and dots are conveniences on top, not the only way through.
 */
/**
 * The rail's inline padding, aligned to the page gutter and used as
 * `scroll-padding-left` too. Without the scroll padding, `snap-start` aligns
 * slides to the raw scrollport edge and mandatory snapping yanks the first
 * slide under the gutter the moment the rail is laid out.
 */
const RAIL_PAD =
  "max(var(--space-gutter), calc((100vw - var(--width-page)) / 2 + var(--space-gutter)))";

export function Screenshots() {
  const railRef = useRef<HTMLUListElement>(null);
  const [index, setIndex] = useState(0);
  const count = screens.items.length;

  const measure = useCallback(() => {
    const rail = railRef.current;
    if (!rail) return;
    const first = rail.children[0] as HTMLElement | undefined;
    const second = rail.children[1] as HTMLElement | undefined;
    if (!first) return;
    const step = second ? second.offsetLeft - first.offsetLeft : first.offsetWidth;
    setIndex(Math.min(count - 1, Math.max(0, Math.round(rail.scrollLeft / step))));
  }, [count]);

  useEffect(() => {
    const rail = railRef.current;
    if (!rail) return;
    let frame = 0;
    const onScroll = () => {
      cancelAnimationFrame(frame);
      frame = requestAnimationFrame(measure);
    };
    rail.addEventListener("scroll", onScroll, { passive: true });
    window.addEventListener("resize", onScroll, { passive: true });
    return () => {
      cancelAnimationFrame(frame);
      rail.removeEventListener("scroll", onScroll);
      window.removeEventListener("resize", onScroll);
    };
  }, [measure]);

  const goTo = useCallback((i: number) => {
    const rail = railRef.current;
    const target = rail?.children[i] as HTMLElement | undefined;
    const first = rail?.children[0] as HTMLElement | undefined;
    if (!rail || !target || !first) return;
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    // Offsets are measured against the first slide, not the rail box, so the
    // rail's own inline padding doesn't shift every target by a gutter.
    rail.scrollTo({
      left: target.offsetLeft - first.offsetLeft,
      behavior: reduced ? "auto" : "smooth",
    });
  }, []);

  return (
    <section id="screens" className="section-y bg-surface">
      <div className="page">
        <div className="flex flex-wrap items-end justify-between gap-8">
          <SectionHeading heading={screens.heading} lead={screens.lead} />

          <div className="flex gap-2.5" role="group" aria-label="Scroll screenshots">
            <RailButton
              direction="chevronLeft"
              label="Previous screen"
              disabled={index === 0}
              onClick={() => goTo(Math.max(0, index - 1))}
            />
            <RailButton
              direction="chevronRight"
              label="Next screen"
              disabled={index >= count - 1}
              onClick={() => goTo(Math.min(count - 1, index + 1))}
            />
          </div>
        </div>
      </div>

      <ul
        ref={railRef}
        tabIndex={0}
        aria-label="OkadaDrop app screens"
        style={{ paddingInline: RAIL_PAD, scrollPaddingLeft: RAIL_PAD }}
        className="scroll-rail mt-12 flex snap-x snap-mandatory gap-6 overflow-x-auto pb-4"
      >
        {screens.items.map((item, i) => {
          const Screen = appScreens[item.screen as ScreenId];
          return (
            <li
              key={item.screen}
              className="w-[238px] flex-none snap-start sm:w-[262px]"
              aria-label={`${i + 1} of ${count}: ${item.title}`}
            >
              <PhoneFrame label={item.alt}>
                <Screen />
              </PhoneFrame>
              <h3 className="mt-6 text-body font-extrabold tracking-[-0.02em] text-ink">
                {item.title}
              </h3>
              <p className="mt-1.5 text-small text-secondary">{item.caption}</p>
            </li>
          );
        })}
      </ul>

      <div className="page mt-6 flex justify-center gap-0.5 lg:justify-start">
        {screens.items.map((item, i) => (
          <button
            key={item.screen}
            type="button"
            onClick={() => goTo(i)}
            aria-label={`Go to ${item.title}`}
            aria-current={i === index ? "true" : undefined}
            className="group grid h-11 w-11 place-items-center rounded-full"
          >
            <span
              className={`block h-2 rounded-full transition-[width,background-color] duration-300 ease-[var(--ease-out-quart)] ${
                i === index
                  ? "w-6 bg-signal"
                  : "w-2 bg-border group-hover:bg-muted"
              }`}
            />
          </button>
        ))}
      </div>
    </section>
  );
}

function RailButton({
  direction,
  label,
  disabled,
  onClick,
}: {
  direction: "chevronLeft" | "chevronRight";
  label: string;
  disabled: boolean;
  onClick: () => void;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={disabled}
      aria-label={label}
      className="grid h-12 w-12 place-items-center rounded-full border border-border bg-surface text-ink transition-[background-color,border-color,opacity] duration-200 hover:border-ink disabled:cursor-not-allowed disabled:border-divider disabled:text-border disabled:hover:border-divider"
    >
      <Icon name={direction} size={20} strokeWidth={2.2} />
    </button>
  );
}
