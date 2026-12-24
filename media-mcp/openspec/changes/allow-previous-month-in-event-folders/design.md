# Design

## Context

`Location.allowed_months` is the single place that decides which capture months a folder accepts; proposals, renames, format fixes and misplaced entries all use it.

## Goals / Non-Goals

**Goals:**
- Widen event folders by one month backwards.

**Non-Goals:**
- Any change for files directly in `yyyy/MM`, or a configurable range.

## Decisions

- Return the three months in calendar order (previous, own, following), so `allowed_months` reads naturally in misplaced entries. Appending the previous month at the end was rejected: the list would be out of order.

## Risks / Trade-offs

- A photo with a camera clock one month early is no longer flagged in an event folder → accepted, the same already holds for one month late.
