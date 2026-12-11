"use client";

// Whether the person may change what a card shows (T92: "each role sees only what it may do"). The Data room sets it from
// `useAbilities(projectId).change`: false only on a firm no (a viewer, QA, or a project shared to read), so the write
// controls of the room's cards and of Start's pieces it draws (the brief, the model risk, what is modelled) are not drawn
// and the page says once that it is read only. Elsewhere, and while the reads answer, it is true: nothing is hidden on a
// guess, and the API refuses whatever a page shows.

import { createContext, useContext } from "react";

const MayWrite = createContext(true);
export const MayWriteProvider = MayWrite.Provider;
/** Whether to draw a control that changes the project. */
export const useMayWrite = () => useContext(MayWrite);
