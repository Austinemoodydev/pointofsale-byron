import type { Route } from "./+types/pwa-help";
import { LegalPage } from "../components/legal/LegalPage";
export const meta: Route.MetaFunction = () => [{ title: "Install Help | DukaOS" }];
export default function PwaHelp() { return <LegalPage document="pwa-help" />; }
