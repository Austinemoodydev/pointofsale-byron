import type { Route } from "./+types/privacy";
import { LegalPage } from "../components/legal/LegalPage";
export const meta: Route.MetaFunction = () => [{ title: "Privacy Policy | DukaOS" }];
export default function Privacy() { return <LegalPage document="privacy" />; }
