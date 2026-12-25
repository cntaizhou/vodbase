<template>
  <div>
    <section class="card">
      <h2>{{ t("exp.jobTitle") }}</h2>
      <p class="muted">{{ t("exp.jobHint") }}</p>
      <div class="row">
        <div style="flex: 1; min-width: 200px">
          <label>{{ t("overview.jobClient") }}</label>
          <t-input v-model="job.client" :placeholder="t('exp.clientPh')" />
        </div>
        <div style="flex: 1; min-width: 160px">
          <label>{{ t("overview.jobDeadline") }}</label>
          <input v-model="job.deadline" type="date" />
        </div>
        <div style="min-width: 150px">
          <label>{{ t("exp.jobStatus") }}</label>
          <t-select v-model="job.delivery_status">
            <t-option value="制作中">{{ t("wb.delivery.making") }}</t-option>
            <t-option value="待客户确认">{{ t("wb.delivery.review") }}</t-option>
            <t-option value="已交付">{{ t("wb.delivery.delivered") }}</t-option>
          </t-select>
        </div>
        <div style="min-width: 130px">
          <label>{{ t("exp.agreedRevisions") }}</label>
          <input v-model="agreedText" type="number" min="0" :placeholder="t('exp.optional')" />
        </div>
      </div>
      <label>{{ t("exp.scope") }}</label>
      <t-input v-model="job.scope" :placeholder="t('exp.scopePh')" />
      <label class="row" style="margin-top: 10px">
        <input v-model="job.promo_authorized" type="checkbox" style="width: auto" />
        {{ t("exp.promoAuth") }}
      </label>
      <label>{{ t("exp.note") }}</label>
      <t-input v-model="job.note" :placeholder="t('exp.optional')" />
      <label>{{ t("exp.reviewers") }}</label>
      <div class="row">
        <t-input v-model="reviewersText" :placeholder="t('exp.reviewersPh')" style="max-width: 360px" />
        <t-button variant="outline" :disabled="jobBusy" @click="saveReviewers">{{ t("exp.reviewersSave") }}</t-button>
      </div>
      <h3>{{ t("exp.rightsTitle") }}</h3>
      <p class="muted">{{ t("exp.rightsHint") }}</p>
      <div class="row">
        <div style="flex: 1; min-width: 180px">
          <label>{{ t("exp.portrait") }}</label>
          <t-input v-model="job.portrait_rights" :placeholder="t('exp.portraitPh')" />
        </div>
        <div style="flex: 1; min-width: 180px">
          <label>{{ t("exp.location") }}</label>
          <t-input v-model="job.location_rights" :placeholder="t('exp.locationPh')" />
        </div>
        <div style="flex: 1; min-width: 180px">
          <label>{{ t("exp.music") }}</label>
          <t-input v-model="job.music_rights" :placeholder="t('exp.musicPh')" />
        </div>
      </div>
      <div class="row" style="margin-top: 10px">
        <t-button theme="primary" variant="base" type="button" :disabled="jobBusy" @click="saveJob">{{ t("exp.saveJob") }}</t-button>
        <t-button theme="default" variant="outline" type="button" :disabled="jobBusy" @click="doPackage">{{ t("exp.package") }}</t-button>
        <t-button theme="default" variant="outline" type="button" :disabled="jobBusy" @click="doDeliver">{{ t("exp.deliver") }}</t-button>
        <t-button theme="default" variant="outline" type="button" :disabled="jobBusy" @click="toggleArchive">{{ info?.archived ? t("wb.unarchive") : t("exp.archive") }}</t-button>
        <t-button theme="default" variant="outline" type="button" :disabled="jobBusy" @click="doDuplicate">{{ t("exp.duplicate") }}</t-button>
        <t-button theme="default" variant="outline" type="button" :disabled="jobBusy" @click="doNextSeason">{{ t("exp.nextSeason") }}</t-button>
        <t-button theme="default" variant="outline" type="button" :disabled="jobBusy" @click="doCostSheet">{{ t("overview.exportCost") }}</t-button>
      </div>
      <p v-if="jobNote" class="muted">{{ jobNote }}</p>
      <p v-if="reviewersNote" class="muted">{{ reviewersNote }}</p>
      <p v-if="info" class="muted">
        {{ t("exp.currentState") }}: {{ job.delivery_status }} · {{ t("exp.revisionRounds") }} {{ info.revision_rounds }}<span v-if="agreedText"> / {{ t("exp.agreed") }} {{ agreedText }}</span>
        <span v-if="info.archived"> · {{ t("exp.archivedAt") }} {{ info.archived_at }}</span>
      </p>
      <p v-if="info?.revision_warning" class="muted">{{ info.revision_warning }}</p>
      <div v-if="info?.delivered_snapshot" class="banner">
        {{ t("exp.snapshot", { path: info.delivered_snapshot }) }}
      </div>
      <div v-for="(item, index) in info?.delivery_history || []" :key="'dh-' + index" class="muted">
        {{ item.at }} · {{ (item.files || []).join("、") }}
      </div>
      <label>{{ t("exp.clientConfirm") }}</label>
      <div class="row">
        <t-input v-model="confirmNote" :placeholder="t('exp.clientConfirmPh')" style="max-width: 360px" />
        <t-button theme="default" variant="outline" type="button" :disabled="jobBusy" @click="recordConfirm">{{ t("exp.recordConfirm") }}</t-button>
      </div>
      <div v-for="(item, index) in info?.client_confirmations || []" :key="'cc-' + index" class="muted">
        {{ item.at }} · {{ item.note }}
      </div>
      <p v-if="packageInfo" class="muted">
        {{ t("exp.package") }}: <a :href="packageInfo.url" target="_blank">{{ packageInfo.file }}</a> ({{ packageInfo.entries.length }} {{ t("exp.files") }}{{ packageInfo.promo_included ? t("exp.promoIncluded") : "" }})
      </p>
      <p v-if="costInfo" class="muted">{{ t("overview.exportCost") }}: <a :href="costInfo.url" target="_blank">{{ costInfo.file }}</a></p>
      <div class="row" style="margin-top: 10px">
        <router-link class="btn secondary" :to="`/project/${ws.projectId.value}/studio/publish`">{{ t("postiz.exportLink") }}</router-link>
        <span class="muted">{{ t("postiz.gateNote") }}</span>
      </div>
    </section>

    <section class="card" id="lang">
      <h2>{{ t("exp.langTitle") }}</h2>
      <p class="muted">{{ t("exp.langHint") }}</p>
      <p v-if="!ws.payload.value.subtitles_ready" class="muted">{{ t("exp.langNeedSubtitles") }}</p>
      <div class="row" style="margin-bottom: 8px">
        <label v-for="(name, code) in langOptions" :key="'lg-' + code" class="field-check">
          <input type="checkbox" style="width: auto" :checked="langPicked.includes(String(code))" @change="toggleLang(String(code))" />
          <span>{{ name }}（{{ code }}）</span>
        </label>
      </div>
      <div class="row">
        <t-button :disabled="langBusy || !langPicked.length || !ws.payload.value.subtitles_ready" @click="translateLangs">{{ langBusy ? t("common.loading") : t("exp.langBtn") }}</t-button>
        <router-link class="btn secondary" :to="`/project/${ws.projectId.value}/studio/voice`">{{ t("exp.langOpenVoice") }}</router-link>
      </div>
      <p v-if="langNote" class="muted">{{ langNote }}</p>
      <p v-if="savedLangList.length" class="muted">{{ t("exp.langSaved", { list: savedLangList.join("、") }) }}</p>
      <p v-else class="muted">{{ t("exp.langNone") }}</p>
    </section>

    <section class="card">
      <h2>{{ t("exp.promoClipsTitle") }}</h2>
      <p class="muted">{{ t("exp.promoClipsHint") }}</p>
      <p v-if="!promo.film_confirmed || !promo.film_exists" class="empty-note">{{ t("exp.promoNeedFilm") }}</p>
      <template v-else>
        <div class="row" style="align-items: flex-end">
          <div>
            <label>{{ t("exp.promoLabelPh") }}</label>
            <input v-model="promoLabel" :placeholder="t('exp.promoDefaultLabel')" style="width: 170px" />
          </div>
          <div>
            <label>{{ t("exp.promoStartShot") }}</label>
            <t-select v-model="promoStartShot" style="width: 170px">
              <t-option v-for="item in promo.shots" :key="'ps-' + item.id" :value="item.id">
                {{ item.id }} · {{ item.start.toFixed(1) }}s
              </t-option>
            </t-select>
          </div>
          <div>
            <label>{{ t("exp.promoEndShot") }}</label>
            <t-select v-model="promoEndShot" style="width: 170px">
              <t-option v-for="item in promo.shots" :key="'pe-' + item.id" :value="item.id">
                {{ item.id }} · {{ item.end.toFixed(1) }}s
              </t-option>
            </t-select>
          </div>
          <t-button :disabled="promoBusy || !promoStartShot || !promoEndShot" @click="makePromoClip">{{ promoBusy ? t("common.loading") : t("exp.promoMake") }}</t-button>
        </div>
        <p class="muted" style="margin-top: 8px">{{ t("exp.promoRule") }}</p>
        <p v-if="promoNote" class="muted">{{ promoNote }}</p>
        <p v-if="!promo.clips.length" class="empty-note">{{ t("exp.promoEmpty") }}</p>
        <div v-for="clip in promo.clips" :key="clip.name" class="cue-row">
          <div class="row" style="justify-content: space-between">
            <strong>{{ clip.name }}</strong>
            <a :href="clip.url" target="_blank" rel="noreferrer">{{ t("shell.openFile") }}</a>
          </div>
          <video :src="clip.url" controls preload="metadata" style="max-width: 360px"></video>
        </div>
        <hr class="divider" />
        <strong>{{ t("exp.promoSpecsTitle") }}</strong>
        <p class="muted" style="font-size: 12px">{{ t("exp.promoSpecsHint") }}</p>
        <div class="row" style="align-items: flex-end">
          <div>
            <label style="margin-top: 0">{{ t("exp.promoSpecsSource") }}</label>
            <t-select v-model="promoSpecSource" style="width: 220px">
              <t-option value="">{{ t("exp.promoSpecsFilm") }}</t-option>
              <t-option v-for="clip in promo.clips" :key="'src-' + clip.name" :value="'宣发/' + clip.name">{{ clip.name }}</t-option>
            </t-select>
          </div>
          <div class="row" style="gap: 10px; padding-bottom: 4px">
            <label v-for="item in specAspects" :key="'sa-' + item" class="field-check">
              <input type="checkbox" style="width: auto" :checked="promoSpecAspects.includes(item)" @change="togglePromoSpec(item)" />
              <span>{{ item }}</span>
            </label>
          </div>
          <t-button variant="outline" :disabled="promoSpecsBusy || !promoSpecAspects.length" @click="exportPromoSpecsNow">{{ promoSpecsBusy ? t("common.loading") : t("exp.promoSpecsBtn") }}</t-button>
        </div>
        <p v-if="promoSpecsNote" class="muted">{{ promoSpecsNote }}</p>
        <p v-if="promoSpecsFiles.length" class="muted">{{ t("exp.promoSpecsList", { list: promoSpecsFiles.join("、") }) }}</p>
      </template>
    </section>

    <section class="card">
      <h2>{{ t("exp.tablesTitle") }}</h2>
      <p class="muted">{{ t("exp.tablesHint") }}</p>
      <div class="row">
        <t-button theme="default" variant="outline" type="button" :disabled="jobBusy" @click="doExportTables">{{ t("exp.exportTables") }}</t-button>
      </div>
      <p v-if="tablesNote" class="muted">{{ tablesNote }}</p>
      <div v-if="tablesFiles.length">
        <div v-for="item in tablesFiles" :key="item.name" class="muted">{{ item.name }}：<a :href="item.url" target="_blank">{{ item.file }}</a></div>
      </div>
    </section>
    <section class="card" v-if="ws.project.value?.kind === 'graphic'">
      <h2>{{ t("exp.printTitle") }}</h2>
      <p class="muted">{{ t("exp.printHint") }}</p>
      <div class="row">
        <div>
          <label>{{ t("exp.widthMm") }}</label>
          <input v-model.number="printWidth" type="number" min="0.1" step="0.1" :placeholder="t('exp.optional')" style="width: 120px" />
        </div>
        <div>
          <label>{{ t("exp.heightMm") }}</label>
          <input v-model.number="printHeight" type="number" min="0.1" step="0.1" :placeholder="t('exp.optional')" style="width: 120px" />
        </div>
        <div>
          <label>{{ t("exp.bleedMm") }}</label>
          <input v-model.number="printBleed" type="number" min="0" step="0.1" :placeholder="t('exp.optional')" style="width: 120px" />
        </div>
        <t-button theme="default" variant="outline" type="button" :disabled="jobBusy" @click="savePrintSpec">{{ t("exp.savePrint") }}</t-button>
        <t-button theme="primary" variant="base" type="button" :disabled="jobBusy || !ws.payload.value.film_confirmed" @click="doExportPrintPdf">{{ t("exp.exportPrint") }}</t-button>
      </div>
      <p v-if="printNote" class="muted">{{ printNote }}</p>
      <p v-if="ws.payload.value.print_spec?.width_mm">
        {{ t("exp.printSpecDone", { w: ws.payload.value.print_spec.width_mm, h: ws.payload.value.print_spec.height_mm, b: ws.payload.value.print_spec.bleed_mm ?? 0 }) }}
      </p>
      <p v-if="ws.payload.value.print_pdf?.file" class="muted">
        {{ t("exp.printPdfLine", { file: ws.payload.value.print_pdf.file, pages: (ws.payload.value.print_pdf.page_mm || []).join(" × "), note: ws.payload.value.print_pdf.note }) }}
      </p>
    </section>
    <section class="card" v-if="ws.project.value?.kind === 'graphic'">
      <h2>{{ t("exp.comicTitle") }}</h2>
      <p class="muted">{{ t("exp.comicHint") }}</p>
      <div class="row">
        <t-button theme="default" variant="outline" type="button" :disabled="comicBusy" @click="doComicCompose">{{ comicBusy ? t("common.loading") : t("exp.comicBtn") }}</t-button>
      </div>
      <p v-if="comicNote" class="muted">{{ comicNote }}</p>
      <p v-if="!comicPages.length" class="empty-note">{{ t("exp.comicEmpty") }}</p>
      <div v-if="comicPages.length" class="row" style="margin-top: 10px; align-items: flex-start">
        <figure v-for="page in comicPages" :key="'comic-' + page.page" style="margin: 0; max-width: 200px">
          <a :href="page.url" target="_blank" rel="noreferrer"><img :src="page.url" :alt="'page ' + page.page" style="max-width: 100%; border-radius: 8px; border: 1px solid #e4dfd4" /></a>
          <figcaption class="muted" style="font-size: 12px">第 {{ page.page }} 页 · {{ (page.panels || []).join("、") }}</figcaption>
        </figure>
      </div>
    </section>
    <section class="card" v-if="ws.project.value?.kind === 'promo'">
      <h2>{{ t("exp.adTitle") }}</h2>
      <p class="muted">{{ t("exp.adHint") }}</p>
      <h3>{{ t("exp.brandTitle") }}</h3>
      <p class="muted">{{ t("exp.brandHint") }}</p>
      <div class="row">
        <div style="flex: 1; min-width: 180px">
          <label>{{ t("exp.brandLogo") }}</label>
          <t-select :placeholder="t('exp.noUse')"  v-model="brandKit.logo_asset_id">
            <t-option value="">{{ t("exp.noUse") }}</t-option>
            <t-option v-for="item in assetOptions" :key="'lg-' + item.id" :value="item.id">{{ item.name }}</t-option>
          </t-select>
        </div>
        <div style="flex: 1; min-width: 180px">
          <label>{{ t("exp.brandEndcard") }}</label>
          <t-select :placeholder="t('exp.noUse')"  v-model="brandKit.endcard_asset_id">
            <t-option value="">{{ t("exp.noUse") }}</t-option>
            <t-option v-for="item in assetOptions" :key="'ec-' + item.id" :value="item.id">{{ item.name }}</t-option>
          </t-select>
        </div>
      </div>
      <div class="row">
        <div style="flex: 1; min-width: 200px">
          <label>{{ t("exp.cta") }}</label>
          <t-input v-model="brandKit.cta_text" :placeholder="t('exp.ctaPh')" />
        </div>
        <div style="flex: 1; min-width: 200px">
          <label>{{ t("exp.footer") }}</label>
          <t-input v-model="brandKit.footer_text" :placeholder="t('exp.footerPh')" />
        </div>
      </div>
      <label class="row" style="margin-top: 6px">
        <input v-model="brandKit.confirmed" type="checkbox" style="width: auto" />
        {{ t("exp.brandConfirm") }}
      </label>
      <div class="row" style="margin-top: 6px">
        <t-button theme="default" variant="outline" type="button" :disabled="jobBusy" @click="saveBrandKit">{{ t("exp.saveBrand") }}</t-button>
      </div>
      <h3>{{ t("exp.options") }}</h3>
      <div class="row">
        <label class="row" style="margin: 0; width: auto"><input v-model="adDurations" type="checkbox" :value="15" style="width: auto" /> {{ t("exp.secOption") }}</label>
        <label class="row" style="margin: 0; width: auto"><input v-model="adDurations" type="checkbox" :value="30" style="width: auto" /> {{ t("exp.sec30Option") }}</label>
        <label class="row" style="margin: 0; width: auto"><input v-model="adAspects" type="checkbox" value="16:9" style="width: auto" /> {{ t("exp.landscape") }}</label>
        <label class="row" style="margin: 0; width: auto"><input v-model="adAspects" type="checkbox" value="9:16" style="width: auto" /> {{ t("exp.vertical") }}</label>
        <label class="row" style="margin: 0; width: auto"><input v-model="adAspects" type="checkbox" value="1:1" style="width: auto" /> {{ t("exp.square") }}</label>
        <label class="row" style="margin: 0; width: auto"><input v-model="adUseBrand" type="checkbox" style="width: auto" /> {{ t("exp.reuseBrand") }}</label>
      </div>
      <div class="row" style="margin-top: 8px">
        <t-button theme="default" variant="outline" type="button" :disabled="jobBusy || !ws.payload.value.film_confirmed || !adDurations.length || !adAspects.length" @click="doExportAdVersions">导出广告版本</t-button>
        <span v-if="!ws.payload.value.film_confirmed" class="muted">{{ t("exp.needFilm") }}</span>
      </div>
      <p v-if="adNote" class="muted">{{ adNote }}</p>
      <div v-for="item in adVersions" :key="item.file" class="muted">
        {{ item.duration }}s · {{ item.aspect }} · {{ item.width }}×{{ item.height }} · {{ item.file }}
        <span v-if="item.safe_zone"> · {{ t("exp.safePassed", { ratio: item.safe_zone.safe_box_ratio }) }}</span>
        <span v-if="item.brand_applied"> · {{ t("exp.brandApplied") }}</span>
      </div>
      <div v-for="item in adSkipped" :key="'skip-' + item.duration" class="muted">{{ t("exp.skipped", { n: item.duration, reason: item.reason }) }}</div>
    </section>
    <section class="card">
      <h2>{{ t("overview.quoteTitle") }}</h2>
      <p class="muted">{{ quote?.note || t("overview.loading") }}</p>
      <div v-if="quote" class="row">
        <span>{{ t("overview.targetDur") }}: {{ quote.duration }}s</span>
        <span>{{ t("overview.shotsWritten") }}: {{ quote.shot_count }} ({{ quote.planned_seconds }}s)</span>
        <span>{{ t("overview.quoteCalls") }}: {{ quote.calls }}</span>
        <span>{{ t("usage.estimate") }}: {{ quote.known_yuan }}</span>
        <span>{{ t("overview.unknownCalls") }}: {{ quote.unknown_calls }}</span>
        <span>{{ t("overview.stage") }}: {{ quote.stage }}</span>
      </div>
    </section>

    <section class="card">
      <h2>{{ t("exp.exportTitle") }}</h2>
      <p v-if="!ws.payload.value.film_confirmed" class="muted">{{ t("exp.needFilm") }}</p>
      <div v-if="ws.payload.value.film_confirmed">
        <label>{{ t("exp.sampleWatermark") }}</label>
        <t-select :placeholder="t('exp.sampleWatermarkDefault')"  v-model="ws.watermarkId.value">
          <t-option value="">{{ t("exp.sampleWatermarkDefault") }}</t-option>
          <t-option v-for="item in watermarks" :key="item.id" :value="item.id">{{ item.name }} ({{ item.kind === "image" ? t("exp.wmKindImage") : t("exp.wmKindText") }})</t-option>
        </t-select>
        <p class="muted">{{ t("exp.wmHint") }}</p>
        <label class="row" style="margin-top: 8px">
          <input v-model="ws.filmWatermark.value" type="checkbox" style="width: auto" />
          {{ t("exp.filmWatermark") }}
        </label>
        <label class="row" style="margin-top: 10px">
          <input v-model="ws.exportJianying.value" type="checkbox" />
          {{ t("project.jianyingAlso") }}
        </label>
        <p class="muted">{{ t("project.jianyingHint") }}</p>
        <div class="row" style="margin-top: 10px">
          <t-button theme="primary" variant="base" @click="ws.exportSample">{{ t("exp.exportSample") }}</t-button>
          <t-button theme="default" variant="outline" @click="ws.exportFilm">{{ t("exp.exportFilm") }}</t-button>
        </div>
        <video v-if="ws.files.value.sample" :src="ws.files.value.sample" controls></video>
        <video v-if="ws.files.value.export" :src="ws.files.value.export" controls></video>
        <p class="muted" v-if="ws.payload.value.watermark_reason">{{ ws.payload.value.watermark_reason }}</p>
        <p class="muted" v-if="ws.payload.value.film_watermark_reason">{{ ws.payload.value.film_watermark_reason }}</p>
        <p v-if="ws.payload.value.sample_file">{{ t("exp.sampleFile", { file: ws.payload.value.sample_file }) }}</p>
        <p v-if="ws.payload.value.export_file">{{ t("exp.exportFile", { file: ws.payload.value.export_file }) }}</p>
        <h3>{{ t("project.jianyingTitle") }}</h3>
        <p class="muted">{{ t("project.jianyingOptional") }}</p>
        <p class="muted">{{ t("project.jianyingWatermark") }}</p>
        <p class="muted" v-if="ws.jianyingStatus.value.note">{{ ws.jianyingStatus.value.note }}</p>
        <p class="muted" v-if="ws.jianyingStatus.value.version">{{ t("project.jianyingVersion") }}{{ ws.jianyingStatus.value.version }}</p>
        <div class="row">
          <t-button theme="default" variant="outline" @click="ws.exportJianyingDraft" :disabled="ws.busy.value">{{ t("project.jianyingExport") }}</t-button>
          <t-button theme="default" variant="outline" @click="ws.installJianyingDraft" :disabled="ws.busy.value || !ws.payload.value.jianying_draft">{{ t("project.jianyingInstall") }}</t-button>
        </div>
        <p v-if="ws.payload.value.jianying_draft?.dir">{{ t("project.jianyingDir") }}{{ ws.payload.value.jianying_draft.dir }}</p>
        <p class="muted" v-if="ws.payload.value.jianying_note">{{ ws.payload.value.jianying_note }}</p>
        <p class="muted" v-if="ws.payload.value.jianying_install_note">{{ ws.payload.value.jianying_install_note }}</p>
        <p class="muted" v-if="ws.payload.value.jianying_error">{{ ws.payload.value.jianying_error }}</p>
        <p v-if="ws.files.value.jianying_note">{{ t("project.jianyingNoteFile") }}{{ ws.files.value.jianying_note }}</p>
        <h3>{{ t("exp.coverTitle") }}</h3>
        <label>{{ t("exp.coverTime") }}</label>
        <input v-model.number="ws.coverTime.value" type="number" step="any" min="0" />
        <label>{{ t("exp.coverText") }}</label>
        <t-input v-model="ws.coverTitle.value" />
        <t-button theme="default" variant="outline" @click="ws.pickCover" :disabled="ws.busy.value">{{ t("exp.pickCover") }}</t-button>
        <img v-if="ws.files.value.cover" :src="ws.files.value.cover" :alt="t('exp.cover')" style="max-width: 240px; margin-top: 10px" />
        <h3>{{ t("exp.deliverables") }}</h3>
        <p class="muted">{{ t("exp.deliverablesHint") }}</p>
        <div class="row">
          <t-button theme="default" variant="outline" @click="ws.exportDeliver({ master: true })">{{ t("exp.master") }}</t-button>
          <t-button theme="default" variant="outline" @click="ws.exportDeliver({ stems: true })">{{ t("exp.stems") }}</t-button>
          <t-button theme="default" variant="outline" @click="ws.exportDeliver({ captions: true })">{{ t("exp.captions") }}</t-button>
          <t-button theme="default" variant="outline" @click="ws.exportDeliver({ cover: true })">{{ t("exp.cover") }}</t-button>
        </div>
        <p v-if="ws.files.value.master">{{ t("exp.masterFile", { file: ws.files.value.master }) }}</p>
        <p v-if="ws.files.value.voice_stem">{{ t("exp.voiceStem", { file: ws.files.value.voice_stem }) }}</p>
        <p v-if="ws.files.value.picture_stem">{{ t("exp.pictureStem", { file: ws.files.value.picture_stem }) }}</p>
        <p v-if="ws.files.value.captions">{{ t("exp.captionsFile", { file: ws.files.value.captions }) }}</p>
        <p v-if="ws.files.value.cover_export">{{ t("exp.coverFile", { file: ws.files.value.cover_export }) }}</p>
        <h3>{{ t("exp.platformTitle") }}</h3>
        <p class="muted">{{ t("exp.platformHint") }}</p>
        <div class="row" style="margin-bottom: 8px">
          <label v-for="item in platforms" :key="item" class="row" style="margin: 0; width: auto">
            <input type="checkbox" style="width: auto" :checked="platformPicked.includes(item)" @change="togglePlatform(item)" />
            <span>{{ item }}</span>
          </label>
        </div>
        <div class="row">
          <t-button theme="default" variant="outline" type="button" :disabled="platformBusy || !platformPicked.length" @click="doExportPlatforms">
            {{ platformBusy ? t("exp.exporting") : t("exp.exportPlatforms") }}
          </t-button>
        </div>
        <p v-if="platformNote" class="muted">{{ platformNote }}</p>
        <div v-if="platformExports.length">
          <div v-for="item in platformExports" :key="item.ratio" class="muted">{{ item.ratio }} · {{ item.width }}×{{ item.height }} · {{ item.file }}</div>
        </div>
        <p v-if="ws.payload.value.review_page" class="muted">{{ t("exp.reviewPage", { file: ws.payload.value.review_page }) }}</p>
      </div>
    </section>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import { api } from "../../api/client";
import { t } from "../../i18n";
import { useWorkspace } from "../../workspace/context";

type JobInfo = {
  job: Record<string, any>;
  revision_rounds: number;
  revision_over: boolean;
  revision_warning: string;
  client_confirmations: { at: string; note: string }[];
  delivery_history: { at: string; snapshot: string; files: string[] }[];
  delivered_snapshot: string;
  archived: boolean;
  archived_at: string;
};
type WatermarkItem = { id: string; name: string; kind: string; text?: string };

const ws = useWorkspace();
const route = useRoute();
const router = useRouter();
const platforms = ref<string[]>(["16:9", "9:16", "1:1", "4:3", "3:4"]);
const platformPicked = ref<string[]>([]);
const platformBusy = ref(false);
const platformNote = ref("");

const job = reactive({
  client: "",
  deadline: "",
  delivery_status: "制作中",
  scope: "",
  promo_authorized: false,
  note: "",
  portrait_rights: "",
  location_rights: "",
  music_rights: "",
});
const agreedText = ref("");
const reviewersText = ref("");
const reviewersNote = ref("");
const jobBusy = ref(false);
const jobNote = ref("");
const info = ref<JobInfo | null>(null);
const confirmNote = ref("");
const packageInfo = ref<{ url: string; file: string; entries: string[]; promo_included: boolean } | null>(null);
const costInfo = ref<{ url: string; file: string } | null>(null);
const quote = ref<{
  duration: number;
  shot_count: number;
  planned_seconds: number;
  calls: number;
  known_yuan: number;
  unknown_calls: number;
  stage: string;
  note: string;
} | null>(null);
const watermarks = ref<WatermarkItem[]>([]);
const tablesNote = ref("");
const promo = ref<{
  film_confirmed: boolean;
  film_exists: boolean;
  shots: { id: string; visual?: string; start: number; duration: number; end: number }[];
  clips: { name: string; url: string; bytes: number }[];
  records?: Record<string, unknown>[];
}>({ film_confirmed: false, film_exists: false, shots: [], clips: [] });
const promoLabel = ref("");
const promoStartShot = ref("");
const promoEndShot = ref("");
const promoBusy = ref(false);
const promoNote = ref("");
const langOptions = ref<Record<string, string>>({});
const specAspects = ["16:9", "9:16", "1:1", "4:3", "3:4"];
const promoSpecAspects = ref<string[]>(["16:9", "9:16", "1:1"]);
const promoSpecSource = ref("");
const promoSpecsBusy = ref(false);
const promoSpecsNote = ref("");
const promoSpecsFiles = computed<string[]>(() => (((ws.payload.value.promo_specs?.items || []) as any[]).map((item) => `${item.aspect} ${item.width}×${item.height}`)));
function togglePromoSpec(item: string) {
  promoSpecAspects.value = promoSpecAspects.value.includes(item) ? promoSpecAspects.value.filter((v) => v !== item) : [...promoSpecAspects.value, item];
}
async function exportPromoSpecsNow() {
  promoSpecsBusy.value = true;
  promoSpecsNote.value = "";
  try {
    const result = (await ws.exportPromoSpecs(promoSpecSource.value, promoSpecAspects.value)) as { items?: unknown[] };
    promoSpecsNote.value = t("exp.promoSpecsDone", { n: (result.items || []).length });
  } catch (err) {
    promoSpecsNote.value = err instanceof Error ? err.message : t("exp.promoSpecsFailed");
  } finally {
    promoSpecsBusy.value = false;
  }
}
const comicBusy = ref(false);
const comicNote = ref("");
const comicPages = computed<{ page: number; file: string; url: string; panels?: string[] }[]>(() => ((ws.payload.value.comic_pages?.pages || []) as any[]));
async function doComicCompose() {
  comicBusy.value = true;
  comicNote.value = "";
  try {
    const result = (await ws.composeComicPages()) as { page_count?: number };
    comicNote.value = t("exp.comicDone", { n: result.page_count ?? 0 });
  } catch (err) {
    comicNote.value = err instanceof Error ? err.message : t("exp.comicFailed");
  } finally {
    comicBusy.value = false;
  }
}
const langPicked = ref<string[]>([]);
const langBusy = ref(false);
const langNote = ref("");
const savedLangList = computed(() => Object.values((ws.payload.value.multilang || {}) as Record<string, any>).map((item: any) => `${item?.name || item?.code || ""}(${item?.code || ""})`));
const assetOptions = ref<{ id: string; name: string; kind: string }[]>([]);
const brandKit = reactive({ logo_asset_id: "", endcard_asset_id: "", cta_text: "", footer_text: "", confirmed: false });
const adDurations = ref<number[]>([15, 30]);
const adAspects = ref<string[]>(["16:9", "9:16", "1:1"]);
const adUseBrand = ref(true);
const adNote = ref("");
const adVersions = computed(() => ((ws.payload.value.ad_versions?.items || []) as Record<string, any>[]));
const adSkipped = computed(() => ((ws.payload.value.ad_versions?.skipped || []) as Record<string, any>[]));

function syncBrandKit() {
  const kit = (ws.payload.value.ad_brand || {}) as Record<string, any>;
  brandKit.logo_asset_id = String(kit.logo_asset_id || "");
  brandKit.endcard_asset_id = String(kit.endcard_asset_id || "");
  brandKit.cta_text = String(kit.cta_text || "");
  brandKit.footer_text = String(kit.footer_text || "");
  brandKit.confirmed = Boolean(kit.confirmed);
}

async function saveBrandKit() {
  jobBusy.value = true;
  adNote.value = "";
  try {
    await ws.saveAdBrand({ ...brandKit });
    adNote.value = t("exp.brandSaved");
    await ws.loadWorkspace("export");
  } catch (err) {
    adNote.value = err instanceof Error ? err.message : t("exp.brandSaveFailed");
  } finally {
    jobBusy.value = false;
  }
}

async function doExportAdVersions() {
  jobBusy.value = true;
  adNote.value = "";
  try {
    const result = (await ws.exportAdVersions(adDurations.value, adAspects.value, adUseBrand.value)) as { items?: unknown[]; skipped?: unknown[]; safe_zone_note?: string };
    adNote.value = t("exp.adExported", { n: (result.items || []).length, note: result.safe_zone_note || "" });
    await ws.loadWorkspace("export");
  } catch (err) {
    adNote.value = err instanceof Error ? err.message : t("exp.adExportFailed");
  } finally {
    jobBusy.value = false;
  }
}

async function loadAssetOptions() {
  try {
    const data = await api<{ items: { id: string; name: string; kind: string; readonly?: boolean; file?: string }[] }>("/api/asset-library");
    assetOptions.value = (data.items || []).filter((item) => !item.readonly && ["logo", "scene", "prop", "character"].includes(item.kind) && item.file);
  } catch {
    assetOptions.value = [];
  }
}
const tablesFiles = ref<{ name: string; file: string; url: string }[]>([]);
const printWidth = ref<number | string>("");
const printHeight = ref<number | string>("");
const printBleed = ref<number | string>("");
const printNote = ref("");

const printPdfUrl = computed(() => {
  const rel = String(ws.payload.value.print_pdf?.file || "");
  const match = rel.match(/^outputs\/(.+)$/);
  return match ? `/media/${match[1]}` : rel;
});

function mediaUrl(rel: string) {
  const match = rel.match(/^outputs\/(.+)$/);
  return match ? `/media/${match[1]}` : rel;
}

function syncPrintSpec() {
  const spec = (ws.payload.value.print_spec || {}) as Record<string, any>;
  printWidth.value = spec.width_mm ?? "";
  printHeight.value = spec.height_mm ?? "";
  printBleed.value = spec.bleed_mm ?? "";
}

function syncTables() {
  const files = (ws.payload.value.tables_export?.files || {}) as Record<string, string>;
  tablesFiles.value = Object.entries(files).map(([name, file]) => ({ name, file, url: mediaUrl(String(file)) }));
}

async function savePrintSpec() {
  jobBusy.value = true;
  printNote.value = "";
  try {
    const spec: Record<string, number | null> = {
      width_mm: printWidth.value === "" ? null : Number(printWidth.value),
      height_mm: printHeight.value === "" ? null : Number(printHeight.value),
      bleed_mm: printBleed.value === "" ? null : Number(printBleed.value),
    };
    await api(`/api/projects/${ws.projectId.value}/intake`, {
      method: "POST",
      body: JSON.stringify({ print_spec: spec }),
    });
    printNote.value = t("exp.printSaved");
    await ws.load(true);
  } catch (err) {
    printNote.value = err instanceof Error ? err.message : t("exp.printSaveFailed");
  } finally {
    jobBusy.value = false;
  }
}

async function doExportPrintPdf() {
  jobBusy.value = true;
  printNote.value = "";
  try {
    await ws.exportPrintPdf();
    printNote.value = t("exp.printExported");
  } catch (err) {
    printNote.value = err instanceof Error ? err.message : t("exp.printExportFailed");
  } finally {
    jobBusy.value = false;
  }
}

async function doExportTables() {
  jobBusy.value = true;
  tablesNote.value = "";
  try {
    await ws.exportTables();
    await ws.load(true);
    tablesNote.value = t("exp.tablesExported");
    syncTables();
  } catch (err) {
    tablesNote.value = err instanceof Error ? err.message : t("exp.tablesExportFailed");
  } finally {
    jobBusy.value = false;
  }
}

const platformExports = computed<{ ratio: string; width: number; height: number; file: string }[]>(() => {
  const data = (ws.payload.value.platform_exports || {}) as Record<string, any>;
  return Object.entries(data).map(([ratio, item]) => {
    const row = (item || {}) as Record<string, any>;
    return { ratio, width: Number(row.width || 0), height: Number(row.height || 0), file: String(row.file || "") };
  });
});
const reviewPageUrl = computed(() => {
  const rel = String(ws.payload.value.review_page || "");
  if (!rel) return "";
  const match = rel.match(/^outputs\/(.+)$/);
  if (!match) return rel;
  return `/media/${match[1]}`;
});

function togglePlatform(value: string) {
  platformPicked.value = platformPicked.value.includes(value)
    ? platformPicked.value.filter((item) => item !== value)
    : [...platformPicked.value, value];
}

function fillJob(data: JobInfo) {
  info.value = data;
  const source = data.job || {};
  job.client = String(source.client || "");
  job.deadline = String(source.deadline || "");
  job.delivery_status = String(source.delivery_status || "制作中");
  job.scope = String(source.scope || "");
  job.promo_authorized = Boolean(source.promo_authorized);
  job.note = String(source.note || "");
  job.portrait_rights = String(source.portrait_rights || "");
  job.location_rights = String(source.location_rights || "");
  job.music_rights = String(source.music_rights || "");
  agreedText.value = source.agreed_revisions === null || source.agreed_revisions === undefined || source.agreed_revisions === ""
    ? ""
    : String(source.agreed_revisions);
}

async function loadJob() {
  try {
    const data = await api<JobInfo>(`/api/projects/${ws.projectId.value}/job`);
    fillJob(data);
  } catch {
    /* 新作品还没有接活信息 */
  }
}

async function loadQuote() {
  try {
    quote.value = await api(`/api/projects/${ws.projectId.value}/quote`);
  } catch {
    quote.value = null;
  }
}

async function loadWatermarks() {
  try {
    const data = await api<{ items: WatermarkItem[]; selected: string }>("/api/watermarks");
    watermarks.value = data.items || [];
    if (!ws.watermarkId.value && data.selected) ws.watermarkId.value = data.selected;
  } catch {
    watermarks.value = [];
  }
}

async function saveReviewers() {
  jobBusy.value = true;
  reviewersNote.value = "";
  try {
    const names = reviewersText.value.split(/[,，\s]+/).map((item) => item.trim()).filter(Boolean);
    await api(`/api/projects/${ws.projectId.value}/reviewers`, { method: "POST", body: JSON.stringify({ usernames: names }) });
    reviewersNote.value = t("exp.reviewersSaved");
  } catch (err) {
    reviewersNote.value = err instanceof Error ? err.message : t("error.requestFailed");
  } finally {
    jobBusy.value = false;
  }
}

async function loadReviewers() {
  try {
    const data = await api<{ reviewers: string[] }>(`/api/projects/${ws.projectId.value}/reviewers`);
    reviewersText.value = (data.reviewers || []).join(", ");
  } catch {
    reviewersText.value = "";
  }
}

async function saveJob() {
  jobBusy.value = true;
  jobNote.value = "";
  try {
    const agreed = agreedText.value.trim() === "" ? null : Number(agreedText.value);
    const data = await api<JobInfo>(`/api/projects/${ws.projectId.value}/job`, {
      method: "POST",
      body: JSON.stringify({ ...job, agreed_revisions: agreed }),
    });
    fillJob(data);
    jobNote.value = t("exp.jobSaved");
  } catch (err) {
    jobNote.value = err instanceof Error ? err.message : t("exp.jobSaveFailed");
  } finally {
    jobBusy.value = false;
  }
}

async function recordConfirm() {
  jobBusy.value = true;
  jobNote.value = "";
  try {
    const data = await api<JobInfo>(`/api/projects/${ws.projectId.value}/client-confirm`, {
      method: "POST",
      body: JSON.stringify({ text: confirmNote.value }),
    });
    fillJob(data);
    confirmNote.value = "";
    jobNote.value = t("exp.clientConfirmSaved");
  } catch (err) {
    jobNote.value = err instanceof Error ? err.message : t("exp.clientConfirmFailed");
  } finally {
    jobBusy.value = false;
  }
}

async function doDeliver() {
  jobBusy.value = true;
  jobNote.value = "";
  try {
    const data = await api<JobInfo>(`/api/projects/${ws.projectId.value}/deliver`, { method: "POST" });
    fillJob(data);
    jobNote.value = t("exp.deliveredSaved");
    await ws.load(true);
    await ws.loadWorkspace("export");
  } catch (err) {
    jobNote.value = err instanceof Error ? err.message : t("exp.deliverFailed");
  } finally {
    jobBusy.value = false;
  }
}

async function toggleArchive() {
  jobBusy.value = true;
  jobNote.value = "";
  try {
    const data = await api<JobInfo>(`/api/projects/${ws.projectId.value}/archive`, {
      method: "POST",
      body: JSON.stringify({ archived: !(info.value?.archived) }),
    });
    fillJob(data);
    jobNote.value = data.archived ? t("exp.archivedSaved") : t("exp.unarchivedSaved");
  } catch (err) {
    jobNote.value = err instanceof Error ? err.message : t("exp.archiveSaveFailed");
  } finally {
    jobBusy.value = false;
  }
}

async function doDuplicate() {
  jobBusy.value = true;
  jobNote.value = "";
  try {
    const data = await api<{ id: string; name: string }>(`/api/projects/${ws.projectId.value}/duplicate`, { method: "POST" });
    await router.push(`/project/${data.id}/studio/home`);
  } catch (err) {
    jobNote.value = err instanceof Error ? err.message : t("exp.duplicateFailed");
  } finally {
    jobBusy.value = false;
  }
}

async function doPackage() {
  jobBusy.value = true;
  jobNote.value = "";
  try {
    packageInfo.value = await api(`/api/projects/${ws.projectId.value}/package`, { method: "POST" });
  } catch (err) {
    jobNote.value = err instanceof Error ? err.message : t("exp.packageFailed");
  } finally {
    jobBusy.value = false;
  }
}

async function doNextSeason() {
  jobBusy.value = true;
  jobNote.value = "";
  try {
    const data = await api<{ id: string; name: string }>(`/api/projects/${ws.projectId.value}/next-season`, { method: "POST" });
    await router.push(`/project/${data.id}/studio/writer`);
  } catch (err) {
    jobNote.value = err instanceof Error ? err.message : t("exp.nextSeasonFailed");
  } finally {
    jobBusy.value = false;
  }
}

async function doCostSheet() {
  jobBusy.value = true;
  jobNote.value = "";
  try {
    const data = await api<{ url: string; file: string }>(`/api/projects/${ws.projectId.value}/cost-sheet`, { method: "POST" });
    costInfo.value = data;
    await loadQuote();
  } catch (err) {
    jobNote.value = err instanceof Error ? err.message : t("exp.costExportFailed");
  } finally {
    jobBusy.value = false;
  }
}

async function doExportPlatforms() {
  platformBusy.value = true;
  platformNote.value = "";
  try {
    await ws.exportPlatforms(platformPicked.value);
    platformNote.value = t("exp.platformExported");
    await ws.load(true);
  } catch (err) {
    platformNote.value = err instanceof Error ? err.message : t("exp.platformExportFailed");
  } finally {
    platformBusy.value = false;
  }
}

function toggleLang(code: string) {
  langPicked.value = langPicked.value.includes(code) ? langPicked.value.filter((item) => item !== code) : [...langPicked.value, code];
}

async function translateLangs() {
  langBusy.value = true;
  langNote.value = "";
  try {
    await ws.translateSubtitles(langPicked.value);
    langNote.value = t("exp.langDone");
    await ws.loadWorkspace("export");
  } catch (err) {
    langNote.value = err instanceof Error ? err.message : t("error.requestFailed");
  } finally {
    langBusy.value = false;
  }
}

async function loadPromo() {
  try {
    const data = await api<typeof promo.value>(`/api/projects/${ws.projectId.value}/promo-clips`);
    promo.value = data;
    if (!promoLabel.value) promoLabel.value = t("exp.promoDefaultLabel");
    if (!promoStartShot.value && data.shots.length) promoStartShot.value = data.shots[0].id;
    if (!promoEndShot.value && data.shots.length) promoEndShot.value = data.shots[Math.min(2, data.shots.length - 1)].id;
  } catch {
    /* 新作品还没有分镜或成片 */
  }
}

async function makePromoClip() {
  const ids = promo.value.shots.map((item) => item.id);
  const a = ids.indexOf(promoStartShot.value);
  const b = ids.indexOf(promoEndShot.value);
  if (a < 0 || b < 0) return;
  const wanted = ids.slice(Math.min(a, b), Math.max(a, b) + 1);
  promoBusy.value = true;
  promoNote.value = "";
  try {
    promo.value = await api<typeof promo.value>(`/api/projects/${ws.projectId.value}/promo-clips`, {
      method: "POST",
      body: JSON.stringify({ label: promoLabel.value || t("exp.promoDefaultLabel"), shot_ids: wanted }),
    });
    promoNote.value = t("exp.promoDone");
    await ws.loadWorkspace("export");
  } catch (err) {
    promoNote.value = err instanceof Error ? err.message : t("exp.promoFailed");
  } finally {
    promoBusy.value = false;
  }
}

watch(
  () => ws.projectId.value,
  () => {
    void loadJob();
    void loadQuote();
    void loadPromo();
    void loadReviewers();
    syncPrintSpec();
    syncTables();
    syncBrandKit();
  },
);
watch(
  () => ws.payload.value.ad_brand,
  () => syncBrandKit(),
  { immediate: true, deep: true },
);
watch(
  () => ws.payload.value.print_spec,
  () => syncPrintSpec(),
  { immediate: true, deep: true },
);
watch(
  () => ws.payload.value.tables_export,
  () => syncTables(),
  { immediate: true, deep: true },
);

onMounted(async () => {
  try {
    const options = await api<{ platforms: string[]; languages?: Record<string, string> }>("/api/workspace/options");
    if (options.platforms?.length) platforms.value = options.platforms;
    if (options.languages) langOptions.value = options.languages;
  } catch {
    /* 使用默认规格 */
  }
  platformPicked.value = [...(ws.payload.value.platform_wanted || [])];
  if (!platformPicked.value.length) platformPicked.value = [...platforms.value];
  await Promise.all([loadJob(), loadQuote(), loadWatermarks(), loadAssetOptions(), loadPromo(), loadReviewers()]);
  if (String(route.query.focus || "") === "lang") {
    setTimeout(() => document.getElementById("lang")?.scrollIntoView({ behavior: "smooth", block: "start" }), 300);
  }
});
</script>
