import type { Route } from "./+types/terms";
import { LegalPage } from "../components/legal/LegalPage";
export const meta: Route.MetaFunction = () => [{ title: "Terms of Service | DukaOS" }];
export default function Terms() { return <LegalPage document="terms" />; }
