# Module 07: UI Appearance & Theming

## Module Scope
Covers client-side Light and Dark visual theme support across all unauthenticated and authenticated banking application views—including Login, Registration (Sign Up), Customer Dashboard, Account Details, Transfers, and Administrator Dashboard—along with system color preference detection, browser/device persistence, accessibility, and graceful error handling.

### Scope & Domain Invariant Boundary
- Theme preference is strictly a **client-side browser/device presentation preference**; it is not stored in user account profiles on the server and does not sync across separate browsers or devices.
- Theme selection and rendering must **never** alter or bypass core banking invariants (no negative balances, exact 2-decimal USD precision, atomic/idempotent transfers, frozen account enforcement), authentication/role authorization boundaries (`customer` vs `admin`), PII isolation, or immutable ledger and audit logging behavior.

---

## US-07.1: Dark and Light Theme Support
**User Story:**  
As a banking application user (unauthenticated visitor, customer, or administrator), I want to switch between Light and Dark visual themes with automatic initial detection and browser persistence, so that I can use every banking screen comfortably in different lighting conditions without losing my preference.

### Use Cases
- **UC-1 (First-Time Visitor Theme Detection):** A visitor opens the banking application on a browser/device with no previously saved theme preference. The application detects the operating system/browser preferred color scheme and renders in `Dark` mode if dark is preferred, or defaults to `Light` mode if light is preferred or no preference is available.
- **UC-2 (Manual Theme Switching Across All Views):** An unauthenticated visitor on the Login or Registration (Sign Up) page, or an authenticated `customer` or `admin` on any protected view (Customer Dashboard, Account Details, Transfers, Admin Dashboard), activates the theme toggle control to switch immediately between `Light` and `Dark` modes without reloading the page or disrupting their current workflow.
- **UC-3 (Theme Persistence Across Reloads, Navigation & Sessions):** After a user explicitly chooses `Light` or `Dark` mode, the selected theme persists on that browser/device across route navigation, full page reloads, sign-in, sign-out, and switching between Customer and Administrator sessions, overriding the operating system/browser preference until the user toggles again.
- **UC-4 (Accessible Interaction & Visual Readability Across Banking Views):** A user operating via pointer, keyboard, or assistive technology uses a clearly labeled, keyboard-accessible theme toggle and views all banking surfaces—cards, forms, inputs, tables, monetary balances, active/frozen account status badges, error/success banners, and modals/dialogs—with consistent contrast and clear legibility in both `Light` and `Dark` modes.

### Business Rules & Constraints
- **Supported Modes:** Only two visual themes are supported: `Light` and `Dark`.
- **Initial Theme Resolution Precedence:**
  1. Valid previously saved user preference on the current browser/device takes highest priority.
  2. If no valid preference is saved, the operating system/browser color scheme preference is respected (`Dark` → Dark mode; `Light` or unavailable/unspecified → Light mode).
  3. Default fallback is `Light` mode.
- **Explicit Override:** Once a user explicitly toggles the theme, that explicit selection overrides the operating system/browser preference for subsequent page loads on the same browser/device.
- **Universal Page Coverage:** The theme toggle control must be accessible on all unauthenticated views (Login, Registration/Sign Up) and all authenticated views (Customer Dashboard, Account Details, Transfers, Admin Dashboard), and the active theme must apply uniformly across the entire visible interface.
- **Immediate, Deterministic Switching:** Toggling switches the visual appearance immediately without requiring a full page reload. Rapid or repeated activations must deterministically alternate between `Light` and `Dark` while keeping the active visual theme, saved preference, and control label/state synchronized.
- **Accessibility Requirements:**
  - The theme toggle control must be keyboard focusable and activatable via standard keyboard keys (`Enter` and `Space`).
  - The toggle control must expose a clear accessible name/label and state so users (including assistive technology users) can identify the current or target mode.
- **Banking Visual Readability:** All banking elements—including account cards, forms, text inputs and placeholders, data tables, monetary balances, transaction amounts, `active`/`frozen` status badges, error and success notification banners, navigation elements, and modal dialogs—must remain clearly legible with unambiguous visual hierarchy in both `Light` and `Dark` modes.
- **Graceful Degradation:**
  - Invalid, empty, or unsupported persisted preference values (e.g., `"sepia"`, `""`, or malformed strings) must be safely ignored and fall back cleanly to the operating system/browser preference or `Light` default without breaking rendering or raising runtime errors.
  - If client-side browser persistence is blocked or unavailable (e.g., privacy restrictions or storage access failure), the application must still load cleanly and support in-session theme toggling without crashing.
- **Session & Security Isolation:** Theme persistence is decoupled from authentication credentials. Logging out or switching between `customer` and `admin` sessions must neither corrupt the active theme state nor leak authenticated views or protected banking data.

### Acceptance Criteria

#### Positive Scenarios
- **AC-1 (Switch Theme on Authenticated Customer and Admin Views):**  
  **Given** an authenticated `customer` or `admin` is viewing any protected banking page (Customer Dashboard, Account Details, Transfers, or Admin Dashboard) in `Light` mode,  
  **When** the user activates the theme toggle control once to switch to `Dark` mode and activates it a second time to switch back to `Light` mode,  
  **Then** the entire visible interface transitions immediately to `Dark` mode on the first activation and returns cleanly to `Light` mode on the second activation without requiring a page reload or disrupting the active session.

- **AC-2 (Switch Theme on Unauthenticated Login and Sign Up Views):**  
  **Given** an unauthenticated visitor is viewing the Login or Registration (Sign Up) page in `Light` mode,  
  **When** the visitor activates the theme toggle control to switch to `Dark` mode and then back to `Light` mode,  
  **Then** the unauthenticated view updates immediately to reflect the selected theme with all form fields, labels, actions, and navigation links clearly styled and legible.

- **AC-3 (Persistence Across Full Page Reload and Route Navigation):**  
  **Given** a user explicitly selects `Dark` mode (or `Light` mode) in a browser with persistence enabled,  
  **When** the user navigates across multiple pages (such as Login → Customer Dashboard → Account Details → Transfers) and triggers a full browser page reload,  
  **Then** the explicitly chosen theme remains active consistently across every navigated view and after the page reload.

- **AC-4 (Initial Load Respects OS/Browser Dark Preference):**  
  **Given** a first-time visitor with no saved theme preference whose operating system/browser indicates a dark color scheme preference,  
  **When** the visitor opens the banking application,  
  **Then** the application automatically renders in `Dark` mode.

- **AC-5 (Initial Load Defaults to Light When Light Preferred or Unspecified):**  
  **Given** a first-time visitor with no saved theme preference whose operating system/browser indicates a light color scheme preference or does not expose a preference,  
  **When** the visitor opens the banking application,  
  **Then** the application renders in `Light` mode by default.

- **AC-6 (Explicit User Selection Overrides OS/Browser Preference):**  
  **Given** a visitor whose operating system/browser prefers `Dark` mode (or `Light` mode),  
  **When** the visitor explicitly toggles to the opposite mode (`Light` or `Dark`) and reloads the application,  
  **Then** the application displays the visitor's explicitly chosen theme rather than reverting to the operating system/browser preference.

- **AC-7 (Keyboard-Accessible and Clearly Labeled Toggle Control):**  
  **Given** a user navigating any unauthenticated or authenticated page via keyboard,  
  **When** the user moves focus to the theme toggle control and activates it using `Enter` or `Space`,  
  **Then** the theme switches immediately, keyboard focus behaves predictably, and the control provides an accurate accessible label/state indicating the current or target mode both before and after activation.

- **AC-8 (Consistent Readability of Banking Indicators in Both Modes):**  
  **Given** the application is rendered in `Dark` mode and in `Light` mode across Customer and Administrator views,  
  **When** a user views account cards, monetary balances, transaction tables, `active` and `frozen` status badges, form inputs, error/success banners, and modal dialogs,  
  **Then** all text, financial amounts, status indicators, interactive controls, and feedback messages remain clearly legible and visually distinguishable in both modes.

#### Negative Scenarios
- **AC-9 (Corrupted or Unsupported Persisted Theme Value):**  
  **Given** the browser's saved theme preference contains an invalid, empty, or unsupported value (such as `"sepia"`, `""`, or malformed text),  
  **When** the user loads the application,  
  **Then** the application safely ignores the invalid value, falls back cleanly to the operating system/browser color preference (or `Light` mode if unavailable), renders normally without runtime errors, and allows valid theme toggling afterward.

- **AC-10 (Unavailable or Blocked Browser Persistence Storage):**  
  **Given** browser client-side persistence is disabled, restricted, or fails when read or written (such as strict privacy mode or a storage access error),  
  **When** the user loads the application and toggles between `Light` and `Dark` modes,  
  **Then** the application renders without crashing, switches themes smoothly in memory for the current session, and throws no uncaught runtime errors.

- **AC-11 (Session Transitions Do Not Corrupt Theme or Leak Protected Access):**  
  **Given** an authenticated `customer` switches to `Dark` mode, logs out, and an `admin` subsequently logs in on the same browser (or vice versa),  
  **When** the sign-out and sign-in transitions complete,  
  **Then** the browser's theme state remains intact and uncorrupted, the prior session's protected views and credentials are fully cleared on logout, and no unauthenticated or cross-role access leak occurs.

- **AC-12 (Rapid / Repeated Theme Toggling Maintains Consistent State):**  
  **Given** a user on any application page,  
  **When** the user activates the theme toggle control rapidly multiple times in succession (for both odd and even toggle counts),  
  **Then** the final active visual theme, persisted preference, and toggle control's accessible label/state remain deterministically synchronized with no visual flicker freeze or label-to-theme mismatch.
