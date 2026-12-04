import { Field as UIField } from "../components/ui/Field";
import { useEffect, useId, useState } from "react";

import ModulePage from "../components/ModulePage";
import { useConfirm } from "../components/ui/ConfirmDialog";
import { useToast } from "../components/ui/Toast";
import { useAuth } from "../context/AuthContext";
import { businessSettingsApi, customerCrmApi, etimsApi, salesApi, tenantBillingApi, type BusinessConfiguration, type EtimsConfiguration, type EtimsDocument, type LoyaltyCampaign, type LoyaltyProgramSettings, type MpesaBranch, type MpesaConfiguration, type MpesaConfigurationAuditLog, type MpesaConfigurationInput, type ReturnPolicy, type TenantBillingStatus } from "../lib/api";

const emptyMpesaForm: MpesaConfigurationInput = {
    name: "", branch: null, environment: "sandbox", account_type: "paybill",
    shortcode: "", consumer_key: "", consumer_secret: "", passkey: "",
    is_active: true, is_default: true,
};
const inputClass = "mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 disabled:bg-slate-100";

export default function Settings() {
    const { user } = useAuth();
    const toast = useToast();
    const [returnPolicy, setReturnPolicy] = useState<ReturnPolicy | null>(null);
    const [businessConfig, setBusinessConfig] = useState<BusinessConfiguration | null>(null);
    const [etims, setEtims] = useState<EtimsConfiguration | null>(null);
    const [etimsDocuments, setEtimsDocuments] = useState<EtimsDocument[]>([]);
    const [savingEtims, setSavingEtims] = useState(false);
    const [loyalty, setLoyalty] = useState<LoyaltyProgramSettings | null>(null);
    const [loyaltyCampaigns, setLoyaltyCampaigns] = useState<LoyaltyCampaign[]>([]);
    const [campaignForm, setCampaignForm] = useState({ name: "", branch: null as number | null, points_multiplier: "2.00", starts_at: "", ends_at: "", is_active: true });
    const [mpesaConfigs, setMpesaConfigs] = useState<MpesaConfiguration[]>([]);
    const [branches, setBranches] = useState<MpesaBranch[]>([]);
    const [mpesaForm, setMpesaForm] = useState<MpesaConfigurationInput>(emptyMpesaForm);
    const [savingReturnPolicy, setSavingReturnPolicy] = useState(false);
    const [savingMpesa, setSavingMpesa] = useState(false);
    const [savingBusiness, setSavingBusiness] = useState(false);
    const [savingLoyalty, setSavingLoyalty] = useState(false);
    const [connectionStatus, setConnectionStatus] = useState<Record<number, "testing" | "success" | "failed">>({});
    const [testPhone, setTestPhone] = useState("");
    const [stkTestStatus, setStkTestStatus] = useState<Record<number, "testing" | "success" | "failed">>({});
    const [stkCheckoutIds, setStkCheckoutIds] = useState<Record<number, string>>({});
    const [selectedMpesaConfig, setSelectedMpesaConfig] = useState<MpesaConfiguration | null>(null);
    const [mpesaAudit, setMpesaAudit] = useState<MpesaConfigurationAuditLog[]>([]);
    const [rotation, setRotation] = useState({ consumer_key: "", consumer_secret: "", passkey: "" });
    const [loading, setLoading] = useState(true);
    const [error, setError] = useState("");
    const [success, setSuccess] = useState("");
    const canEdit = user?.role === "owner" || user?.role === "manager";

    useEffect(() => {
        let cancelled = false;
        Promise.all([salesApi.returnPolicy(), salesApi.getMpesaConfigurations(), salesApi.getMpesaBranches(), businessSettingsApi.get(), customerCrmApi.loyaltySettings(), customerCrmApi.loyaltyCampaigns(), etimsApi.configuration(), etimsApi.documents()])
            .then(([policy, configs, branchList, businessSettings, loyaltySettings, campaigns, etimsConfig, documents]) => {
                if (!cancelled) { setReturnPolicy(policy); setMpesaConfigs(configs); setBranches(branchList); setBusinessConfig(businessSettings); setLoyalty(loyaltySettings); setLoyaltyCampaigns(campaigns); setEtims(etimsConfig); setEtimsDocuments(documents); }
            })
            .catch((err) => { console.error(err); if (!cancelled) setError("Unable to load settings."); })
            .finally(() => { if (!cancelled) setLoading(false); });
        return () => { cancelled = true; };
    }, []);

    async function saveReturnPolicy() {
        if (!returnPolicy || !canEdit) return;
        try {
            setSavingReturnPolicy(true); setError(""); setSuccess("");
            setReturnPolicy(await salesApi.updateReturnPolicy(returnPolicy));
            setSuccess("Return policy saved successfully.");
        } catch (err) { console.error(err); setError("Unable to save return policy settings."); }
        finally { setSavingReturnPolicy(false); }
    }

    async function saveLoyaltySettings() {
        if (!loyalty || !canEdit) return;
        try {
            setSavingLoyalty(true); setError(""); setSuccess("");
            setLoyalty(await customerCrmApi.updateLoyaltySettings(loyalty));
            setSuccess("Loyalty program settings saved.");
        } catch (err) { console.error(err); setError("Unable to save loyalty settings."); }
        finally { setSavingLoyalty(false); }
    }

    async function createCampaign() {
        if (!campaignForm.name.trim() || !campaignForm.starts_at || !campaignForm.ends_at) { setError("Campaign name, start and end are required."); return; }
        try {
            const saved = await customerCrmApi.createLoyaltyCampaign({ ...campaignForm, name: campaignForm.name.trim(), starts_at: new Date(campaignForm.starts_at).toISOString(), ends_at: new Date(campaignForm.ends_at).toISOString() });
            setLoyaltyCampaigns((items) => [saved, ...items]);
            setCampaignForm({ name: "", branch: null, points_multiplier: "2.00", starts_at: "", ends_at: "", is_active: true });
            setSuccess("Loyalty campaign created.");
        } catch { setError("Unable to create loyalty campaign."); }
    }

    async function deleteCampaign(id: number) {
        try {
            await customerCrmApi.deleteLoyaltyCampaign(id);
            setLoyaltyCampaigns((items) => items.filter((item) => item.id !== id));
        } catch { setError("Unable to delete loyalty campaign."); }
    }

    async function saveBusinessConfiguration() {
        if (!businessConfig || !canEdit) return;
        try {
            setSavingBusiness(true); setError(""); setSuccess("");
            setBusinessConfig(await businessSettingsApi.update(businessConfig));
            setSuccess("Business, receipt, currency and tax settings saved.");
        } catch (err) { console.error(err); setError("Unable to save business settings."); }
        finally { setSavingBusiness(false); }
    }

    async function saveEtims(test = false) {
        if (!etims || !canEdit) return;
        try { setSavingEtims(true); setError(""); const saved = await etimsApi.saveConfiguration(etims); setEtims({...saved,cmc_key:""}); if(test) await etimsApi.test(); setSuccess(test ? "eTIMS sandbox/live connection verified." : "eTIMS configuration saved securely."); }
        catch(err:any){setError(err?.response?.data?.detail || "Unable to save or test eTIMS configuration.");}
        finally{setSavingEtims(false);}
    }

    async function saveMpesaConfiguration() {
        if (!canEdit) return;
        if (!mpesaForm.name.trim() || !mpesaForm.shortcode.trim() || !mpesaForm.consumer_key?.trim() || !mpesaForm.consumer_secret?.trim()) {
            setError("Configuration name, shortcode, Consumer Key and Consumer Secret are required."); return;
        }
        try {
            setSavingMpesa(true); setError(""); setSuccess("");
            const saved = await salesApi.saveMpesaConfiguration({ ...mpesaForm, name: mpesaForm.name.trim(), shortcode: mpesaForm.shortcode.trim() });
            setMpesaConfigs((current) => [...current, saved]);
            setMpesaForm({ ...emptyMpesaForm });
            setSuccess("M-PESA configuration saved.");
        } catch (err) { console.error(err); setError("Unable to save M-PESA configuration."); }
        finally { setSavingMpesa(false); }
    }

    async function testMpesaConfiguration(configId: number) {
        setConnectionStatus((current) => ({ ...current, [configId]: "testing" }));
        try {
            const result = await salesApi.testMpesaConfiguration(configId);
            setConnectionStatus((current) => ({ ...current, [configId]: "success" }));
            toast.success(result.message);
        } catch (error) {
            setConnectionStatus((current) => ({ ...current, [configId]: "failed" }));
            const message = (error as { response?: { data?: { message?: string } } })
                ?.response?.data?.message ?? "M-PESA connection failed.";
            toast.error(`${message} Check the M-PESA credentials and try again.`);
        }
    }

    async function testMpesaSTK(configId: number) {
        if (!testPhone.trim()) { toast.error("Enter an M-PESA phone number before starting the test."); return; }
        setStkTestStatus((current) => ({ ...current, [configId]: "testing" }));
        try {
            const result = await salesApi.testMpesaSTK(configId, testPhone.trim());
            setStkTestStatus((current) => ({ ...current, [configId]: "success" }));
            if (result.checkout_request_id) setStkCheckoutIds((current) => ({ ...current, [configId]: result.checkout_request_id! }));
            toast.success(result.message);
        } catch (error) {
            setStkTestStatus((current) => ({ ...current, [configId]: "failed" }));
            const detail = (error as { response?: { data?: { detail?: string } } })
                ?.response?.data?.detail ?? "STK test failed.";
            toast.error(`${detail} Check the phone number and M-PESA setup, then try again.`);
        }
    }

    async function activateMpesa(configId: number) {
        try {
            setError("");
            const activated = await salesApi.activateMpesaConfiguration(configId);
            setMpesaConfigs((items) => items.map((item) => item.id === configId ? activated : item));
            setSuccess("Production M-PESA configuration activated.");
        } catch (activationError) {
            setError((activationError as { response?: { data?: { detail?: string } } })?.response?.data?.detail ?? "Unable to activate production M-PESA.");
        }
    }

    async function openMpesaOperations(config: MpesaConfiguration) {
        setSelectedMpesaConfig(config);
        setRotation({ consumer_key: "", consumer_secret: "", passkey: "" });
        try { setMpesaAudit(await salesApi.mpesaConfigurationAudit(config.id)); }
        catch { setError("Unable to load M-PESA audit history."); }
    }

    async function rotateMpesaCredentials() {
        if (!selectedMpesaConfig || !rotation.consumer_key || !rotation.consumer_secret || !rotation.passkey) { setError("Enter all three replacement credentials."); return; }
        try {
            const updated = await salesApi.updateMpesaConfiguration(selectedMpesaConfig.id, rotation);
            setMpesaConfigs((items) => items.map((item) => item.id === updated.id ? updated : item));
            setSelectedMpesaConfig(updated); setRotation({ consumer_key: "", consumer_secret: "", passkey: "" });
            setMpesaAudit(await salesApi.mpesaConfigurationAudit(updated.id));
            setSuccess("Credentials rotated. Re-test before production can be reactivated.");
        } catch { setError("Unable to rotate M-PESA credentials."); }
    }

    return <ModulePage title="Settings" description="Configure business, branch, tax, payment and system settings.">
        {error && <div className="mb-4 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">{error}</div>}
        {success && <div className="mb-4 rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-700">{success}</div>}
        {loading ? <p className="text-sm text-slate-500">Loading settings...</p> : <div className="space-y-6">
            {user?.role === "owner" && <TenantBillingPanel phone={user.phone ?? ""} />}
            <nav aria-label="Settings sections" className="sticky top-0 z-20 flex gap-2 overflow-x-auto rounded-xl border border-slate-200 bg-white/95 px-3 py-2 backdrop-blur">{[['business-settings','Business'],['etims-settings','eTIMS'],['loyalty-settings','Loyalty'],['mpesa-settings','M-PESA'],['returns-settings','Returns']].map(([id,label]) => <a key={id} href={`#${id}`} className="shrink-0 rounded-lg px-3 py-2 text-sm font-medium text-slate-600 hover:bg-slate-100">{label}</a>)}</nav>
            {businessConfig && <div id="business-settings" className="scroll-mt-20"><BusinessSettingsPanel config={businessConfig} setConfig={setBusinessConfig} canEdit={canEdit} saving={savingBusiness} onSave={() => void saveBusinessConfiguration()} /></div>}
            {etims && <div id="etims-settings" className="scroll-mt-20"><EtimsSettingsPanel config={etims} setConfig={setEtims} documents={etimsDocuments} canEdit={canEdit} saving={savingEtims} onSave={(test)=>void saveEtims(test)} onRetry={async(id)=>{await etimsApi.retry(id);setEtimsDocuments(await etimsApi.documents());}} /></div>}
            {loyalty && <section id="loyalty-settings" className="scroll-mt-20 rounded-2xl border border-violet-200 bg-white p-6">
                <p className="text-xs font-semibold uppercase tracking-wide text-violet-700">Customer retention</p>
                <h2 className="mt-1 text-lg font-semibold text-slate-900">Loyalty Program</h2>
                <p className="mt-1 text-sm text-slate-500">Control earning, redemption limits and automatic point expiry.</p>
                <div className="mt-5 grid gap-4 md:grid-cols-3">
                    <div className="pt-6"><Check label="Enable loyalty program" disabled={!canEdit} checked={loyalty.enabled} onChange={(enabled) => setLoyalty({ ...loyalty, enabled })} /></div>
                    <Field label="Spend required per point"><input type="number" min="0.01" step="0.01" disabled={!canEdit} className={inputClass} value={loyalty.spend_per_point} onChange={(e) => setLoyalty({ ...loyalty, spend_per_point: e.target.value })} /></Field>
                    <Field label="Minimum qualifying sale"><input type="number" min="0" step="0.01" disabled={!canEdit} className={inputClass} value={loyalty.minimum_sale_amount} onChange={(e) => setLoyalty({ ...loyalty, minimum_sale_amount: e.target.value })} /></Field>
                    <Field label="Value per point"><input type="number" min="0.01" step="0.01" disabled={!canEdit} className={inputClass} value={loyalty.value_per_point} onChange={(e) => setLoyalty({ ...loyalty, value_per_point: e.target.value })} /></Field>
                    <Field label="Minimum redemption points"><input type="number" min="1" step="1" disabled={!canEdit} className={inputClass} value={loyalty.minimum_redemption_points} onChange={(e) => setLoyalty({ ...loyalty, minimum_redemption_points: Number(e.target.value) })} /></Field>
                    <Field label="Maximum redemption %"><input type="number" min="0.01" max="100" step="0.01" disabled={!canEdit} className={inputClass} value={loyalty.max_redemption_percent} onChange={(e) => setLoyalty({ ...loyalty, max_redemption_percent: e.target.value })} /></Field>
                    <Field label="Points expiry days (0 = never)"><input type="number" min="0" step="1" disabled={!canEdit} className={inputClass} value={loyalty.points_expiry_days} onChange={(e) => setLoyalty({ ...loyalty, points_expiry_days: Number(e.target.value) })} /></Field>
                </div>
                {canEdit && <button type="button" disabled={savingLoyalty} onClick={() => void saveLoyaltySettings()} className="mt-6 rounded-lg bg-violet-700 px-4 py-2.5 text-sm font-semibold text-white disabled:opacity-50">{savingLoyalty ? "Saving..." : "Save Loyalty Settings"}</button>}
                <div className="mt-6 border-t border-slate-200 pt-5"><h3 className="font-semibold text-slate-900">Points campaigns</h3>
                    {canEdit && <div className="mt-3 grid gap-3 md:grid-cols-3"><Field label="Campaign name"><input className={inputClass} value={campaignForm.name} onChange={(e) => setCampaignForm({ ...campaignForm, name: e.target.value })} /></Field><Field label="Branch"><select className={inputClass} value={campaignForm.branch ?? ""} onChange={(e) => setCampaignForm({ ...campaignForm, branch: e.target.value ? Number(e.target.value) : null })}><option value="">All branches</option>{branches.map((branch) => <option key={branch.id} value={branch.id}>{branch.name}</option>)}</select></Field><Field label="Points multiplier"><input type="number" min="0.01" step="0.01" className={inputClass} value={campaignForm.points_multiplier} onChange={(e) => setCampaignForm({ ...campaignForm, points_multiplier: e.target.value })} /></Field><Field label="Starts"><input type="datetime-local" className={inputClass} value={campaignForm.starts_at} onChange={(e) => setCampaignForm({ ...campaignForm, starts_at: e.target.value })} /></Field><Field label="Ends"><input type="datetime-local" className={inputClass} value={campaignForm.ends_at} onChange={(e) => setCampaignForm({ ...campaignForm, ends_at: e.target.value })} /></Field><div className="pt-6"><button type="button" onClick={() => void createCampaign()} className="rounded-lg bg-brand-600 px-4 py-2 text-sm font-semibold text-white">Create campaign</button></div></div>}
                    <div className="mt-4 space-y-2">{loyaltyCampaigns.length === 0 ? <p className="text-sm text-slate-500">No points campaigns configured.</p> : loyaltyCampaigns.map((campaign) => <div key={campaign.id} className="flex items-center justify-between rounded-lg border border-slate-200 p-3 text-sm"><div><strong>{campaign.name}</strong><p className="text-slate-500">{campaign.points_multiplier}× points · {campaign.branch_name || "All branches"} · {new Date(campaign.starts_at).toLocaleString()} – {new Date(campaign.ends_at).toLocaleString()}</p></div>{canEdit && <button type="button" onClick={() => void deleteCampaign(campaign.id)} className="text-red-600">Delete</button>}</div>)}</div>
                </div>
            </section>}
            <section id="mpesa-settings" className="scroll-mt-20 rounded-2xl border border-slate-200 bg-white p-6">
                <p className="text-xs font-semibold uppercase tracking-wide text-emerald-700">Payments</p>
                <h2 className="mt-1 text-lg font-semibold text-slate-900">M-PESA</h2>
                <p className="mt-1 text-sm text-slate-500">Configure a business-wide account or override it for a specific branch. Saved credentials are encrypted and never displayed again.</p>
                {canEdit ? <div className="mt-5 grid gap-4 md:grid-cols-2">
                    <Field label="Configuration Name"><input className={inputClass} value={mpesaForm.name} onChange={(e) => setMpesaForm({ ...mpesaForm, name: e.target.value })} /></Field>
                    <Field label="Scope"><select className={inputClass} value={mpesaForm.branch ?? ""} onChange={(e) => setMpesaForm({ ...mpesaForm, branch: e.target.value ? Number(e.target.value) : null })}><option value="">Entire Business</option>{branches.map((branch) => <option key={branch.id} value={branch.id}>{branch.name}</option>)}</select></Field>
                    <Field label="Environment"><select className={inputClass} value={mpesaForm.environment} onChange={(e) => setMpesaForm({ ...mpesaForm, environment: e.target.value as "sandbox" | "production" })}><option value="sandbox">Sandbox</option><option value="production">Production</option></select></Field>
                    <Field label="Account Type"><select className={inputClass} value={mpesaForm.account_type} onChange={(e) => setMpesaForm({ ...mpesaForm, account_type: e.target.value as "paybill" | "till" })}><option value="paybill">PayBill</option><option value="till">Till Number</option></select></Field>
                    <Field label="Shortcode"><input className={inputClass} inputMode="numeric" value={mpesaForm.shortcode} onChange={(e) => setMpesaForm({ ...mpesaForm, shortcode: e.target.value })} /></Field>
                    <SecretField label="Consumer Key" value={mpesaForm.consumer_key ?? ""} onChange={(value) => setMpesaForm({ ...mpesaForm, consumer_key: value })} />
                    <SecretField label="Consumer Secret" value={mpesaForm.consumer_secret ?? ""} onChange={(value) => setMpesaForm({ ...mpesaForm, consumer_secret: value })} />
                    <SecretField label="STK Passkey" value={mpesaForm.passkey ?? ""} onChange={(value) => setMpesaForm({ ...mpesaForm, passkey: value })} />
                    <div className="flex items-center gap-6 text-sm text-slate-700 md:col-span-2"><Check label="Active" checked={mpesaForm.is_active} onChange={(value) => setMpesaForm({ ...mpesaForm, is_active: value })} /><Check label="Default" checked={mpesaForm.is_default} onChange={(value) => setMpesaForm({ ...mpesaForm, is_default: value })} /></div>
                    <div className="md:col-span-2"><button type="button" disabled={savingMpesa} onClick={() => void saveMpesaConfiguration()} className="rounded-lg bg-emerald-700 px-4 py-2.5 text-sm font-semibold text-white hover:bg-emerald-800 disabled:opacity-50">{savingMpesa ? "Saving..." : "Save M-PESA Configuration"}</button></div>
                </div> : <p className="mt-5 text-sm text-slate-500">Only an owner or manager can configure M-PESA.</p>}
                <div className="mt-7 border-t border-slate-200 pt-5"><h3 className="text-sm font-semibold text-slate-900">Saved configurations</h3>
                    {mpesaConfigs.length === 0 ? <p className="mt-2 text-sm text-slate-500">No M-PESA configurations yet.</p> : <div className="mt-3 grid gap-3 md:grid-cols-2">{mpesaConfigs.map((config) => <article key={config.id} className="rounded-xl border border-slate-200 p-4"><div className="flex items-start justify-between gap-3"><div><h4 className="font-semibold text-slate-900">{config.name}</h4><p className="text-sm text-slate-500">{config.branch_name ?? "Business-wide"}</p></div><span className={`rounded-full px-2 py-1 text-xs font-medium ${config.is_active ? "bg-emerald-100 text-emerald-700" : "bg-slate-100 text-slate-600"}`}>{config.is_active ? "Active" : "Inactive"}</span></div><p className="mt-3 text-sm text-slate-700">{config.account_type === "paybill" ? "PayBill" : "Till"} {config.shortcode}</p><p className="mt-1 text-xs font-medium uppercase tracking-wide text-slate-500">{config.environment}{config.is_default ? " · Default" : ""}</p>{config.connection_verified_at && <p className="mt-2 text-xs text-emerald-700">Credentials verified</p>}{config.production_activated_at && <p className="mt-1 text-xs font-semibold text-emerald-700">Production activated</p>}{connectionStatus[config.id] === "success" && <p className="mt-3 text-sm font-medium text-emerald-700">● Connection successful</p>}{connectionStatus[config.id] === "failed" && <p className="mt-3 text-sm font-medium text-red-700">● Connection failed</p>}{canEdit && <button type="button" disabled={!config.is_active || connectionStatus[config.id] === "testing"} onClick={() => void testMpesaConfiguration(config.id)} className="mt-4 rounded-lg border border-emerald-700 px-3 py-2 text-sm font-semibold text-emerald-700 hover:bg-emerald-50 disabled:cursor-not-allowed disabled:opacity-50">{connectionStatus[config.id] === "testing" ? "Testing..." : "Test Connection"}</button>}{user?.role === "owner" && config.environment === "production" && !config.production_activated_at && <button type="button" disabled={!config.connection_verified_at} onClick={() => void activateMpesa(config.id)} className="ml-2 mt-4 rounded-lg bg-emerald-700 px-3 py-2 text-sm font-semibold text-white disabled:opacity-40">Activate Production</button>}{canEdit && config.environment === "sandbox" && <div className="mt-4 border-t border-slate-100 pt-4"><input type="tel" placeholder="0712345678" value={testPhone} onChange={(e) => setTestPhone(e.target.value)} className={inputClass} /><button type="button" disabled={!config.is_active || connectionStatus[config.id] !== "success" || stkTestStatus[config.id] === "testing"} onClick={() => void testMpesaSTK(config.id)} className="mt-3 rounded-lg bg-brand-600 px-3 py-2 text-sm font-semibold text-white hover:bg-brand-700 disabled:cursor-not-allowed disabled:opacity-50">{stkTestStatus[config.id] === "testing" ? "Sending..." : "Send Sandbox STK Test"}</button>{stkTestStatus[config.id] === "success" && <p className="mt-2 text-sm font-medium text-emerald-700">● STK request accepted</p>}{stkTestStatus[config.id] === "failed" && <p className="mt-2 text-sm font-medium text-red-700">● STK test failed</p>}{stkCheckoutIds[config.id] && <p className="mt-1 break-all text-xs text-slate-500">CheckoutRequestID: {stkCheckoutIds[config.id]}</p>}</div>}</article>)}</div>}
                </div>
                {canEdit && <div className="mt-6 border-t border-slate-200 pt-5"><h3 className="font-semibold">Credential rotation &amp; audit</h3><select className={inputClass} value={selectedMpesaConfig?.id ?? ""} onChange={(event) => { const config = mpesaConfigs.find((item) => item.id === Number(event.target.value)); if (config) void openMpesaOperations(config); }}><option value="">Select configuration</option>{mpesaConfigs.map((config) => <option key={config.id} value={config.id}>{config.name}</option>)}</select>{selectedMpesaConfig && <div className="mt-4 grid gap-4 md:grid-cols-2"><div className="space-y-3"><SecretField label="New Consumer Key" value={rotation.consumer_key} onChange={(value) => setRotation({ ...rotation, consumer_key: value })} /><SecretField label="New Consumer Secret" value={rotation.consumer_secret} onChange={(value) => setRotation({ ...rotation, consumer_secret: value })} /><SecretField label="New STK Passkey" value={rotation.passkey} onChange={(value) => setRotation({ ...rotation, passkey: value })} /><button type="button" onClick={() => void rotateMpesaCredentials()} className="rounded-lg bg-amber-700 px-3 py-2 text-sm font-semibold text-white">Rotate credentials</button></div><div><h4 className="text-sm font-semibold">Recent audit events</h4><div className="mt-2 max-h-56 space-y-2 overflow-auto">{mpesaAudit.length === 0 ? <p className="text-sm text-slate-500">No audit events.</p> : mpesaAudit.map((log) => <div key={log.id} className="rounded-lg bg-slate-50 p-2 text-xs"><p className="font-semibold">{log.action.replaceAll("_", " ")}</p><p className="text-slate-500">{log.actor_name} · {new Date(log.created_at).toLocaleString()}</p><p className="text-slate-500">{log.changed_fields.join(", ") || "No secret values exposed"}</p></div>)}</div></div></div>}</div>}
            </section>
            {returnPolicy && <section id="returns-settings" className="scroll-mt-20 rounded-2xl border border-slate-200 bg-white p-6"><h2 className="text-lg font-semibold text-slate-900">Returns &amp; Refunds</h2><p className="mt-1 text-sm text-slate-500">Configure return windows, authorization limits and approvals.</p><div className="mt-5 grid gap-4 md:grid-cols-2"><Field label="Return Window (Days)"><input type="number" min="0" disabled={!canEdit} value={returnPolicy.return_window_days} onChange={(e) => setReturnPolicy({ ...returnPolicy, return_window_days: Number(e.target.value) })} className={inputClass} /></Field><Field label="Cashier Return Limit"><input type="number" min="0" step="0.01" disabled={!canEdit} value={returnPolicy.cashier_max_return_amount} onChange={(e) => setReturnPolicy({ ...returnPolicy, cashier_max_return_amount: e.target.value })} className={inputClass} /></Field></div><div className="mt-5 space-y-3 text-sm text-slate-700"><Check label="Require original receipt" checked={returnPolicy.require_receipt} disabled={!canEdit} onChange={(value) => setReturnPolicy({ ...returnPolicy, require_receipt: value })} /><Check label="Require manager approval" checked={returnPolicy.manager_approval_required} disabled={!canEdit} onChange={(value) => setReturnPolicy({ ...returnPolicy, manager_approval_required: value })} /><Check label="Allow manager late-return override" checked={returnPolicy.allow_return_after_window_for_manager} disabled={!canEdit} onChange={(value) => setReturnPolicy({ ...returnPolicy, allow_return_after_window_for_manager: value })} /></div>{canEdit && <button type="button" disabled={savingReturnPolicy} onClick={() => void saveReturnPolicy()} className="mt-6 rounded-lg bg-brand-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-brand-700 disabled:opacity-50">{savingReturnPolicy ? "Saving..." : "Save Return Policy"}</button>}</section>}
        </div>}
    </ModulePage>;
}

function TenantBillingPanel({ phone }: { phone: string }) {
    const [billing, setBilling] = useState<TenantBillingStatus | null>(null);
    const [phoneNumber, setPhoneNumber] = useState(phone);
    const [loadingBilling, setLoadingBilling] = useState(true);
    const [saving, setSaving] = useState(false);
    const [billingError, setBillingError] = useState("");
    const [message, setMessage] = useState("");

    async function refresh() {
        setBilling(await tenantBillingApi.status());
    }

    useEffect(() => {
        setPhoneNumber(phone);
    }, [phone]);

    useEffect(() => {
        void refresh().catch(() => setBillingError("Unable to load billing status."))
            .finally(() => setLoadingBilling(false));
    }, []);

    async function startPayment(purpose: "activation" | "renewal") {
        setSaving(true);
        setBillingError("");
        setMessage("");
        try {
            const result = await tenantBillingApi.startStk(purpose, phoneNumber);
            setMessage(`${result.customer_message} Amount: KSh ${Number(result.amount).toLocaleString()}.`);
            await refresh();
        } catch (error) {
            setBillingError((error as { response?: { data?: { detail?: string } } }).response?.data?.detail ?? "Unable to start M-PESA payment.");
        } finally {
            setSaving(false);
        }
    }

    if (loadingBilling) return <p className="text-sm text-slate-500">Loading billing information...</p>;
    if (!billing) return billingError ? <p className="rounded-lg bg-red-50 p-3 text-sm text-red-700">{billingError}</p> : null;

    const activation = billing.activation_fee_due;
    const dueDate = activation ? billing.trial_ends_at : billing.subscription_ends_at;
    return <section className="rounded-2xl border border-indigo-200 bg-white p-6">
        <p className="text-xs font-semibold uppercase tracking-wide text-indigo-700">DukaOS hosted service</p>
        <h2 className="mt-1 text-lg font-semibold">License and billing</h2>
        <p className="mt-1 text-sm text-slate-600">One-time setup and license: KSh 30,000. Hosting, backups, updates, and support: KSh 3,000 per month. Initial activation is KSh 33,000 (setup plus first month); renewals are KSh 3,000. License covers one business and one branch.</p>
        <div className="mt-4 rounded-lg bg-slate-50 p-3 text-sm">
            <p>Status: <strong className="capitalize">{billing.status.replace("_", " ")}</strong></p>
            {dueDate && <p className="mt-1">Current period ends: {new Date(dueDate).toLocaleDateString()}</p>}
            {billing.grace_ends_at && billing.status === "past_due" && <p className="mt-1">Grace period ends: {new Date(billing.grace_ends_at).toLocaleDateString()}</p>}
            {billing.pending_payment && <p className="mt-1">M-PESA payment pending: KSh {Number(billing.pending_payment.amount).toLocaleString()}. Complete the prompt on your phone, then refresh this page.</p>}
        </div>
        {(billing.status === "trial" || billing.status === "past_due" || billing.status === "active") && <div className="mt-4 flex flex-wrap items-end gap-3">
            <label className="text-sm font-medium">M-PESA phone<input className={inputClass} value={phoneNumber} onChange={(event) => setPhoneNumber(event.target.value)} placeholder="07xx xxx xxx" /></label>
            {billing.pending_payment ? <button type="button" onClick={() => void refresh().catch(() => setBillingError("Unable to refresh billing status."))} className="rounded-lg border px-4 py-2.5 text-sm font-semibold">Refresh status</button> : <button type="button" disabled={saving} onClick={() => void startPayment(activation ? "activation" : "renewal")} className="rounded-lg bg-indigo-700 px-4 py-2.5 text-sm font-semibold text-white disabled:opacity-50">{saving ? "Starting M-PESA..." : activation ? "Pay setup + first month · KSh 33,000" : "Pay monthly service · KSh 3,000"}</button>}
        </div>}
        {message && <p className="mt-3 text-sm text-emerald-700">{message}</p>}
        {billingError && <p className="mt-3 text-sm text-red-700">{billingError}</p>}
    </section>;
}

function Field({ label, children, hint }: { label: string; children: React.ReactElement<Record<string, unknown>>; hint?: string }) { const id = useId(); return <UIField id={`settings-${id}`} label={label} hint={hint}>{children}</UIField>; }

function SecretField({ label, value, onChange }: { label: string; value: string; onChange: (value: string) => void }) { return <Field label={label}><input type="password" autoComplete="new-password" className={inputClass} value={value} onChange={(e) => onChange(e.target.value)} /></Field>; }
function Check({ label, checked, disabled, onChange }: { label: string; checked: boolean; disabled?: boolean; onChange: (value: boolean) => void }) { return <label className="flex items-center gap-2"><input type="checkbox" checked={checked} disabled={disabled} onChange={(e) => onChange(e.target.checked)} />{label}</label>; }

function EtimsSettingsPanel({config,setConfig,documents,canEdit,saving,onSave,onRetry}:{config:EtimsConfiguration;setConfig:(v:EtimsConfiguration)=>void;documents:EtimsDocument[];canEdit:boolean;saving:boolean;onSave:(test:boolean)=>void;onRetry:(id:number)=>void}) {
    const confirm = useConfirm();
    const changeEnvironment = async (environment: "sandbox" | "production") => {
        if (environment === "production" && config.environment !== "production") {
            const confirmed = await confirm({ title: "Switch eTIMS to production?", message: "Saved and tested configuration can submit real taxpayer invoices to KRA. Confirm production credentials and device approval before continuing.", confirmLabel: "Switch to production", variant: "danger" });
            if (!confirmed) return;
        }
        setConfig({ ...config, environment });
    };
    return <section className="rounded-2xl border border-blue-200 bg-white p-6"><p className="text-xs font-semibold uppercase tracking-wide text-blue-700">Kenya Revenue Authority</p><div className="flex flex-wrap items-start justify-between gap-3"><div><h2 className="mt-1 text-lg font-semibold">eTIMS system-to-system integration</h2><p className="mt-1 text-sm text-slate-500">Each business connects its own taxpayer, branch and device. Start in sandbox, verify, then deliberately switch to production.</p></div><span className={`rounded-full px-3 py-1 text-xs font-semibold ${config.enabled?"bg-emerald-100 text-emerald-800":"bg-slate-100 text-slate-600"}`}>{config.enabled?`${config.environment} enabled`:"Optional / disabled"}</span></div><div className="mt-5 grid gap-4 md:grid-cols-3"><div className="pt-6"><Check label="Enable eTIMS" disabled={!canEdit} checked={config.enabled} onChange={enabled=>setConfig({...config,enabled})}/></div><Field label="Environment"><select disabled={!canEdit} className={inputClass} value={config.environment} onChange={e=>void changeEnvironment(e.target.value as "sandbox"|"production")}><option value="sandbox">Sandbox</option><option value="production">Live / production</option></select></Field><Field label="Integration"><select disabled={!canEdit} className={inputClass} value={config.integration_type} onChange={e=>setConfig({...config,integration_type:e.target.value as "oscu"|"vscu"})}><option value="oscu">OSCU (online)</option><option value="vscu">VSCU</option></select></Field><Field label="Taxpayer KRA PIN"><input disabled={!canEdit} className={inputClass} value={config.kra_pin} onChange={e=>setConfig({...config,kra_pin:e.target.value.toUpperCase()})}/></Field><Field label="KRA branch office ID"><input disabled={!canEdit} className={inputClass} value={config.branch_id} onChange={e=>setConfig({...config,branch_id:e.target.value})}/></Field><Field label="Device serial number"><input disabled={!canEdit} className={inputClass} value={config.device_serial} onChange={e=>setConfig({...config,device_serial:e.target.value})}/></Field><SecretField label={config.credentials_configured?"Replace CMC key (leave blank to retain)":"CMC key"} value={config.cmc_key||""} onChange={cmc_key=>setConfig({...config,cmc_key})}/><div className="space-y-3 pt-6"><Check label="Automatically submit every completed sale" disabled={!canEdit} checked={config.auto_submit} onChange={auto_submit=>setConfig({...config,auto_submit})}/><Check label="Require buyer PIN for requested invoices" disabled={!canEdit} checked={config.require_customer_pin} onChange={require_customer_pin=>setConfig({...config,require_customer_pin})}/></div></div>{config.environment==="production"&&<p className="mt-4 rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm text-amber-800">Live mode transmits real taxpayer invoices to KRA. Verify the sandbox connection and KRA device approval first.</p>}{canEdit&&<div className="mt-5 flex gap-3"><button disabled={saving} onClick={()=>onSave(false)} className="rounded-lg bg-brand-600 px-4 py-2.5 text-sm font-semibold text-white">Save eTIMS</button><button disabled={saving} onClick={()=>onSave(true)} className="rounded-lg border border-blue-300 px-4 py-2.5 text-sm font-semibold text-blue-800">Save & test connection</button></div>}<div className="mt-6 border-t pt-5"><h3 className="font-semibold">Recent fiscal documents</h3><div className="mt-3 overflow-x-auto"><table className="w-full text-left text-sm"><thead className="text-xs uppercase text-slate-500"><tr><th className="p-2">Sale</th><th className="p-2">Type</th><th className="p-2">KRA number</th><th className="p-2">Status</th><th className="p-2"/></tr></thead><tbody>{documents.slice(0,10).map(d=><tr key={d.id} className="border-t"><td className="p-2">{d.sale_number}</td><td className="p-2">{d.document_type.replace("_"," ")}</td><td className="p-2">{d.invoice_number||"—"}</td><td className="p-2">{d.status}{d.error_message&&<div className="max-w-xs truncate text-xs text-red-600" title={d.error_message}>{d.error_message}</div>}</td><td className="p-2 text-right">{d.status==="failed"&&<button onClick={()=>onRetry(d.id)} className="text-blue-700">Retry</button>}</td></tr>)}</tbody></table></div></div></section>
}

function BusinessSettingsPanel({ config, setConfig, canEdit, saving, onSave }: { config: BusinessConfiguration; setConfig: (value: BusinessConfiguration) => void; canEdit: boolean; saving: boolean; onSave: () => void }) {
    const business = config.business;
    const general = config.business_settings;
    const receipt = config.receipt_settings;
    const tax = config.tax_settings;
    const cash = config.cash_pos_settings;
    const changeBusiness = (patch: Partial<typeof business>) => setConfig({ ...config, business: { ...business, ...patch } });
    const changeGeneral = (patch: Partial<typeof general>) => setConfig({ ...config, business_settings: { ...general, ...patch } });
    const changeReceipt = (patch: Partial<typeof receipt>) => setConfig({ ...config, receipt_settings: { ...receipt, ...patch } });
    const changeTax = (patch: Partial<typeof tax>) => setConfig({ ...config, tax_settings: { ...tax, ...patch } });
    const changeCash = (patch: Partial<typeof cash>) => setConfig({ ...config, cash_pos_settings: { ...cash, ...patch } });
    return <section className="rounded-2xl border border-slate-200 bg-white p-6">
        <p className="text-xs font-semibold uppercase tracking-wide text-emerald-700">Business setup</p>
        <div className="mt-4 grid gap-6 xl:grid-cols-2">
            <div><h2 className="text-lg font-semibold text-slate-900">Business &amp; Currency</h2><div className="mt-4 grid gap-4 md:grid-cols-2">
                <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-sm md:col-span-2">
                    <p className="font-medium text-slate-800">Designed for product-based retail</p>
                    <p className="mt-1 text-slate-600">Manage a product catalog, stock, and checkout. DukaOS does not currently include dedicated restaurant, pharmacy-dispensing, or appointment-booking workflows.</p>
                </div>
                <Field label="Business Name"><input disabled={!canEdit} className={inputClass} value={business.name} onChange={(e) => changeBusiness({ name: e.target.value })} /></Field>
                <Field label="Trading Name"><input disabled={!canEdit} className={inputClass} value={business.trading_name ?? ""} onChange={(e) => changeBusiness({ trading_name: e.target.value || null })} /></Field>
                <Field label="Phone"><input disabled={!canEdit} className={inputClass} value={business.phone} onChange={(e) => changeBusiness({ phone: e.target.value })} /></Field>
                <Field label="Email"><input type="email" disabled={!canEdit} className={inputClass} value={business.email ?? ""} onChange={(e) => changeBusiness({ email: e.target.value || null })} /></Field>
                <Field label="Address"><input disabled={!canEdit} className={inputClass} value={business.address ?? ""} onChange={(e) => changeBusiness({ address: e.target.value || null })} /></Field>
                <Field label="KRA PIN"><input disabled={!canEdit} className={inputClass} value={business.kra_pin ?? ""} onChange={(e) => changeBusiness({ kra_pin: e.target.value.toUpperCase() || null })} /></Field>
                <Field label="Logo URL"><input type="url" disabled={!canEdit} className={inputClass} value={business.logo_url ?? ""} onChange={(e) => changeBusiness({ logo_url: e.target.value || null })} placeholder="https://…" /></Field>
                <Field label="Currency"><select disabled={!canEdit} className={inputClass} value={business.currency} onChange={(e) => changeBusiness({ currency: e.target.value })}><option value="KES">KES — Kenyan Shilling</option><option value="USD">USD — US Dollar</option><option value="EUR">EUR — Euro</option><option value="GBP">GBP — Pound Sterling</option></select></Field>
                <Field label="Timezone"><select disabled={!canEdit} className={inputClass} value={general.timezone} onChange={(e) => changeGeneral({ timezone: e.target.value })}><option value="Africa/Nairobi">Africa/Nairobi</option><option value="UTC">UTC</option></select></Field>
                <Field label="Invoice Prefix"><input disabled={!canEdit} className={inputClass} value={general.invoice_prefix} onChange={(e) => changeGeneral({ invoice_prefix: e.target.value })} /></Field>
                <Field label="Receipt Prefix"><input disabled={!canEdit} className={inputClass} value={general.receipt_prefix} onChange={(e) => changeGeneral({ receipt_prefix: e.target.value })} /></Field>
            </div></div>
            <div><h2 className="text-lg font-semibold text-slate-900">Receipt</h2><div className="mt-4 grid gap-4 md:grid-cols-2">
                <Field label="Paper Size"><select disabled={!canEdit} className={inputClass} value={receipt.paper_size} onChange={(e) => changeReceipt({ paper_size: e.target.value as "58mm" | "80mm" | "a4" })}><option value="58mm">58 mm</option><option value="80mm">80 mm</option><option value="a4">A4</option></select></Field>
                <Field label="Receipt Header"><input disabled={!canEdit} className={inputClass} value={receipt.receipt_header} onChange={(e) => changeReceipt({ receipt_header: e.target.value })} /></Field>
                <Field label="Receipt Footer"><input disabled={!canEdit} className={inputClass} value={receipt.receipt_footer} onChange={(e) => changeReceipt({ receipt_footer: e.target.value })} /></Field>
                <div className="space-y-2 md:col-span-2"><Check label="Show business name" disabled={!canEdit} checked={receipt.show_business_name} onChange={(value) => changeReceipt({ show_business_name: value })} /><Check label="Show phone" disabled={!canEdit} checked={receipt.show_phone} onChange={(value) => changeReceipt({ show_phone: value })} /><Check label="Show address" disabled={!canEdit} checked={receipt.show_address} onChange={(value) => changeReceipt({ show_address: value })} /></div>
            </div><div className={`mx-auto mt-5 border border-dashed border-slate-300 bg-slate-50 p-4 text-center text-sm text-slate-700 ${receipt.paper_size === "58mm" ? "max-w-[220px]" : receipt.paper_size === "80mm" ? "max-w-[300px]" : "max-w-md"}`}><p className="text-xs uppercase text-slate-500">Receipt preview</p>{business.logo_url && <img src={business.logo_url} alt="Business logo" className="mx-auto mt-2 h-12 max-w-32 object-contain" />}{receipt.receipt_header && <p className="mt-2">{receipt.receipt_header}</p>}{receipt.show_business_name && <p className="mt-2 font-bold">{business.trading_name || business.name}</p>}{receipt.show_phone && <p>{business.phone}</p>}{receipt.show_address && business.address && <p>{business.address}</p>}<div className="my-3 border-t border-dashed border-slate-300" /><p>RCP-000001</p><p className="mt-3">{receipt.receipt_footer}</p></div></div>
            <div className="xl:col-span-2"><h2 className="text-lg font-semibold text-slate-900">Tax</h2><p className="mt-1 text-sm text-slate-500">These defaults are configurable and do not override product-level tax rates.</p><div className="mt-4 grid gap-4 md:grid-cols-3"><Field label="Tax Name"><input disabled={!canEdit} className={inputClass} value={tax.tax_name} onChange={(e) => changeTax({ tax_name: e.target.value })} /></Field><Field label="Default Tax Rate %"><input type="number" min="0" max="100" step="0.01" disabled={!canEdit || !tax.tax_enabled} className={inputClass} value={tax.default_tax_rate} onChange={(e) => changeTax({ default_tax_rate: e.target.value })} /></Field><div className="space-y-2 pt-6"><Check label="Enable tax" disabled={!canEdit} checked={tax.tax_enabled} onChange={(value) => changeTax({ tax_enabled: value })} /><Check label="Prices include tax" disabled={!canEdit || !tax.tax_enabled} checked={tax.prices_include_tax} onChange={(value) => changeTax({ prices_include_tax: value })} /></div></div></div>
            <div className="xl:col-span-2"><h2 className="text-lg font-semibold text-slate-900">Cash &amp; POS</h2><p className="mt-1 text-sm text-slate-500">Operational controls used by the live cash drawer workflow.</p><div className="mt-4 grid gap-4 md:grid-cols-2"><Field label="Cash-out approval threshold"><input type="number" min="0" step="0.01" disabled={!canEdit} className={inputClass} value={cash.cash_out_approval_threshold} onChange={(e) => changeCash({ cash_out_approval_threshold: e.target.value })} /></Field><div className="space-y-2 pt-6"><Check label="Require an open cashier shift" disabled={!canEdit} checked={cash.require_open_shift} onChange={(value) => changeCash({ require_open_shift: value })} /><Check label="Allow multiple cashier shifts per day" disabled={!canEdit} checked={cash.allow_multiple_shifts_per_day} onChange={(value) => changeCash({ allow_multiple_shifts_per_day: value })} /><Check label="Require approval above threshold" disabled={!canEdit} checked={cash.require_cash_out_approval} onChange={(value) => changeCash({ require_cash_out_approval: value })} /><Check label="Allow negative stock" disabled={!canEdit} checked={cash.allow_negative_stock} onChange={(value) => changeCash({ allow_negative_stock: value })} /></div></div></div>
        </div>
        {canEdit ? <button type="button" disabled={saving} onClick={onSave} className="mt-6 rounded-lg bg-brand-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-brand-700 disabled:opacity-50">{saving ? "Saving..." : "Save Business Settings"}</button> : <p className="mt-6 text-sm text-slate-500">Only an owner or manager can update these settings.</p>}
    </section>;
}
