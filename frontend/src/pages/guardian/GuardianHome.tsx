import { get } from "../../api/client";
import type { GuardianView } from "../../api/types";
import { Card, Empty, ErrorMessage, Notice, PageHeader, Spinner, useLoad } from "../../components/ui";
import { SafetyResources } from "../../components/widgets";
import { useI18n } from "../../i18n";
import { GuardianPreview } from "../client/Settings";

export function GuardianHome() {
  const { t } = useI18n();
  const { data, loading, error } = useLoad(() => get<GuardianView[]>("/guardian/clients"));
  return (
    <>
      <PageHeader title={t("guardian.title")} subtitle={t("guardian.subtitle")} />
      <Notice>{t("guardian.guardianExplain")}</Notice>
      <ErrorMessage error={error} />
      {loading ? (
        <Spinner />
      ) : !data?.length ? (
        <Empty title={t("guardian.noLinks")} />
      ) : (
        data.map((v) => (
          <Card key={v.client_id} title={v.client_name}>
            <GuardianPreview view={v} />
          </Card>
        ))
      )}
      <div style={{ marginTop: "1rem" }}>
        <SafetyResources />
      </div>
    </>
  );
}
