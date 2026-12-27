<template>
  <main class="page">
    <div class="page-head">
      <div>
        <h1>{{ t("settings.title") }}</h1>
        <p class="muted">{{ t("settings.lead") }}</p>
      </div>
    </div>
    <div v-if="passwordIsDefault" class="banner" style="background: #fff7e6; border-color: #d9b36c; margin-bottom: 12px">
      <strong>{{ t("settings.defaultPwdTitle") }}</strong>
      <span>{{ t("settings.defaultPwdHint") }}</span>
      <a href="#mypassword" class="btn small" style="margin-left: 8px">{{ t("auth.changeTitle") }}</a>
    </div>
    <nav class="anchor-nav" :aria-label="t('settings.nav')">
      <a href="#status">{{ t("settings.statusTitle") }}</a>
      <a href="#basic">{{ t("settings.basicTitle") }}</a>
      <a v-if="isAdmin" href="#accounts">{{ t("auth.accountsTitle") }}</a>
      <router-link v-if="isAdmin" to="/models">{{ t("nav.models") }}</router-link>
      <router-link v-if="isAdmin" to="/model-defaults">{{ t("nav.modelDefaults") }}</router-link>
      <router-link v-if="isAdmin" to="/cost">{{ t("nav.cost") }}</router-link>
      <a v-if="isAdmin" href="#postiz">{{ t("postiz.settingsTitle") }}</a>
      <a href="#usage">{{ t("settings.usageTitle") }}</a>
      <a href="#env">{{ t("settings.envTitle") }}</a>
      <a v-if="isAdmin" href="#backup">{{ t("settings.backupTitle") }}</a>
      <a href="#fonts">{{ t("settings.fontsTitle") }}</a>
      <a href="#wm">{{ t("settings.wmTitle") }}</a>
      <a href="#agent">{{ t("settings.agentTitle") }}</a>
      <a v-if="isAdmin" href="#service">{{ t("settings.serviceTitle") }}</a>
      <a v-if="isAdmin" href="#disk">{{ t("settings.diskTitle") }}</a>
      <a href="#habits">{{ t("settings.habitsTitle") }}</a>
    </nav>
    <section class="card" id="status">
      <div class="row" style="justify-content: space-between; align-items: flex-start; flex-wrap: wrap">
        <div>
          <h2>{{ t("settings.statusTitle") }}</h2>
          <p class="muted">{{ t("settings.statusHint") }}</p>
        </div>
        <t-button theme="default" variant="outline" size="small" type="button" @click="loadStatus">{{ t("common.refresh") }}</t-button>
      </div>
      <div v-if="status" class="status-tags">
        <t-tag variant="light" theme="default" class="status-pill" :title="status.local_url || ''">
          {{ t("top.local", { url: status.local_url || "127.0.0.1" }) }}
        </t-tag>
        <t-tag variant="light" :theme="status.env?.ready ? 'success' : 'warning'" class="status-pill">
          {{ status.env?.ready ? t("top.envReady") : t("top.envWait") }}
        </t-tag>
        <t-tag variant="light" :theme="status.gpu_in_use === true ? 'success' : 'default'" class="status-pill" :title="status.gpu_detail || ''">
          {{ gpuText }}
        </t-tag>
        <t-tag variant="light" theme="default" class="status-pill">
          {{ t("top.disk") }} {{ status.disk?.free_mb ?? 0 }} MB
        </t-tag>
        <t-tag v-for="url in status.lan_urls || []" :key="url" variant="light" theme="default" class="status-pill" :title="url">
          {{ t("top.lan") }} {{ url }}
        </t-tag>
        <t-tag variant="light" theme="default" class="status-pill">
          {{ t("top.costLimit") }} {{ status.cost_limit === null || status.cost_limit === undefined ? t("top.costUnset") : status.cost_limit + " " + t("top.yuan") }}
        </t-tag>
        <t-tag variant="light" :theme="(status.usable_models || 0) > 0 ? 'success' : 'warning'" class="status-pill">
          {{ (status.usable_models || 0) > 0 ? t("top.models", { n: status.usable_models || 0 }) : t("top.noModels") }}
        </t-tag>
      </div>
      <p v-else class="muted">{{ t("common.loading") }}</p>
      <p v-if="status?.public_note" class="muted" style="font-size: 12px; margin-top: 8px">{{ status.public_note }}</p>
    </section>
    <section class="card" id="postiz" v-if="isAdmin">
      <h2>{{ t("postiz.settingsTitle") }}</h2>
      <p class="muted">{{ t("postiz.settingsHint") }}</p>
      <div v-if="postizStatus" class="banner">
        <div>
          {{ t("postiz.serviceLine", {
            installed: postizStatus.installed ? t("postiz.yes") : t("postiz.no"),
            running: postizStatus.running ? t("postiz.yes") : t("postiz.no"),
            reachable: postizStatus.reachable ? t("postiz.yes") : t("postiz.no"),
            url: postizStatus.url || postizConfig?.base_url || "http://127.0.0.1:4007",
          }) }}
        </div>
        <div class="muted">{{ t("postiz.dataLine", { dir: postizStatus.data_dir || "runtime/postiz" }) }}</div>
        <div class="muted">{{ postizStatus.postgres }} · {{ postizStatus.redis }} · {{ postizStatus.temporal }}</div>
        <div class="muted">{{ t("postiz.licenseLine", { license: postizStatus.license || "AGPL-3.0" }) }} · {{ postizStatus.repo }}</div>
        <div v-if="postizInstall?.state && postizInstall.state !== 'idle'" class="muted">
          {{ t("postiz.installState", { state: postizInstall.state }) }}<span v-if="postizInstall.error"> · {{ postizInstall.error }}</span>
        </div>
      </div>
      <div class="row" style="margin-top: 8px; flex-wrap: wrap">
        <t-button theme="default" variant="outline" type="button" :disabled="postizBusy" @click="postizAction('install')">{{ t("postiz.installBtn") }}</t-button>
        <t-button theme="default" variant="outline" type="button" :disabled="postizBusy" @click="postizAction('start')">{{ t("postiz.startBtn") }}</t-button>
        <t-button theme="default" variant="outline" type="button" :disabled="postizBusy" @click="postizAction('stop')">{{ t("postiz.stopBtn") }}</t-button>
        <t-button theme="default" variant="outline" type="button" :disabled="postizBusy" @click="loadPostiz">{{ t("common.refresh") }}</t-button>
        <a class="btn secondary" :href="postizConsoleUrl" target="_blank" rel="noreferrer">{{ t("postiz.openConsole") }} ↗</a>
      </div>
      <div class="postiz-guide">
        <h3>{{ t("postiz.consoleTitle") }}</h3>
        <ol class="postiz-steps">
          <li>{{ t("postiz.consoleStep1") }}</li>
          <li>{{ t("postiz.consoleStep2") }}</li>
          <li>{{ t("postiz.consoleStep3") }}</li>
          <li>{{ t("postiz.consoleStep4") }}</li>
        </ol>
      </div>
      <p class="muted">{{ postizMessage }}</p>
      <label style="margin-top: 10px">{{ t("postiz.baseUrl") }}</label>
      <t-input v-model="postizBaseUrl" placeholder="http://127.0.0.1:4007" style="max-width: 320px" />
      <label style="margin-top: 8px">{{ t("postiz.apiKey") }}</label>
      <div class="row">
        <t-input v-model="postizKey" type="password" autocomplete="off" :placeholder="postizConfig?.api_key_masked ? t('postiz.keyKeep', { mask: postizConfig.api_key_masked }) : t('postiz.keyPh')" style="max-width: 320px" />
        <t-button theme="default" variant="outline" type="button" :disabled="postizBusy" @click="savePostizConfig">{{ t("common.save") }}</t-button>
        <t-button theme="default" variant="outline" type="button" :disabled="postizBusy" @click="testPostiz">{{ t("postiz.testBtn") }}</t-button>
      </div>
      <p class="muted">{{ t("postiz.keyNote") }}</p>
    </section>
    <section class="card" id="basic">
      <h2>{{ t("settings.basicTitle") }}</h2>
      <div class="form-grid">
        <div>
          <label>{{ t("settings.language") }}</label>
          <t-select v-model="language">
            <t-option value="zh-CN">{{ t("lang.zh") }}</t-option>
            <t-option value="en">{{ t("lang.en") }}</t-option>
          </t-select>
        </div>
        <div>
          <label>{{ t("settings.defaultAspect") }}</label>
          <t-select v-model="defaultAspect">
            <t-option v-for="item in allowedAspects" :key="item" :value="item">{{ item }}</t-option>
          </t-select>
        </div>
        <div>
          <label>{{ t("settings.outputDir") }}</label>
          <t-input v-model="outputDir" placeholder="outputs/" />
          <p class="muted" style="font-size: 12px">{{ t("settings.outputDirHint", { path: outputDirResolved || "outputs/" }) }}</p>
        </div>
        <div>
          <label>{{ t("settings.costLimit") }}</label>
          <t-input v-model="costLimit" :placeholder="t('settings.costLimitPh')" />
        </div>
      </div>
      <div style="margin-top: 12px">
        <div class="muted" style="font-size: 12.5px; font-weight: 600">{{ t("settings.platforms") }}</div>
        <t-checkbox-group v-model="defaultPlatforms" style="margin-top: 4px">
          <t-checkbox v-for="item in allowedAspects" :key="item" :value="item">{{ item }}</t-checkbox>
        </t-checkbox-group>
      </div>
      <div style="margin-top: 8px; max-width: 220px">
        <label>{{ t("settings.trashRetention") }}</label>
        <t-input-number v-model="trashRetentionDays" min="0" max="3650" theme="normal" />
        <p class="muted" style="font-size: 12px">{{ t("settings.trashHint", { n: trashCount }) }}</p>
      </div>
      <div class="form-grid" style="margin-top: 8px">
        <div>
          <label>{{ t("settings.lanTitle") }}</label>
          <t-select v-model="listenHost" :disabled="!isAdmin">
            <t-option value="127.0.0.1">{{ t("settings.lanLocal") }}</t-option>
            <t-option value="0.0.0.0">{{ t("settings.lanAll") }}</t-option>
          </t-select>
          <p class="muted" style="font-size: 12px">{{ t("settings.lanHint") }}</p>
          <p class="muted" style="font-size: 12px">{{ t("settings.lanActive", { host: settingsState.listen_host_active || "127.0.0.1" }) }}</p>
          <p v-if="settingsState.lan_urls?.length" class="muted" style="font-size: 12px">{{ t("settings.lanUrls", { list: settingsState.lan_urls.join("、") }) }}</p>
        </div>
      </div>
      <div class="actions-bar">
        <t-button theme="primary" variant="base" @click="save">{{ t("common.save") }}</t-button>
      </div>
      <p class="muted">{{ message }}</p>
    </section>
    <section class="card" id="accounts" v-if="isAdmin">
      <h2>{{ t("auth.accountsTitle") }}</h2>
      <p class="muted">{{ t("auth.accountsHint") }}</p>
      <p class="muted" style="font-size: 12px">{{ t("auth.accountsReviewerNote") }}</p>
      <div class="row" style="margin-bottom: 8px; align-items: flex-end">
        <div>
          <label>{{ t("auth.username") }}</label>
          <t-input v-model="newAccount.username" :placeholder="t('auth.usernamePh')" style="width: 170px" />
        </div>
        <div>
          <label>{{ t("auth.password") }}</label>
          <t-input v-model="newAccount.password" type="password" :placeholder="t('auth.passwordPh')" style="width: 170px" />
        </div>
        <div>
          <label>{{ t("auth.role") }}</label>
          <t-select v-model="newAccount.role" style="width: 140px">
            <t-option value="user">{{ t("auth.roleUser") }}</t-option>
            <t-option value="reviewer">{{ t("auth.roleReviewer") }}</t-option>
            <t-option value="admin">{{ t("auth.roleAdmin") }}</t-option>
          </t-select>
        </div>
        <t-button :disabled="accountBusy || !newAccount.username.trim() || newAccount.password.length < 4" @click="addAccount">{{ t("auth.accountsAdd") }}</t-button>
      </div>
      <p v-if="accountMessage" class="muted">{{ accountMessage }}</p>
      <p v-if="!accounts.length" class="muted">{{ t("auth.accountsEmpty") }}</p>
      <div v-for="item in accounts" :key="'acc-' + item.id" class="list-row">
        <div class="list-row-main">
          <strong>{{ item.username }} <span class="status-pill" :class="item.disabled ? '' : 'ok'">{{ roleText(item.role) }}</span></strong>
          <span class="muted">{{ t("auth.status") }}: {{ item.disabled ? t("auth.disabled") : t("auth.enabled") }} · {{ t("auth.createdAt") }}: {{ item.created_at }}</span>
        </div>
        <div class="list-row-actions">
          <t-button variant="outline" size="small" :disabled="accountBusy" @click="openReset(item)">{{ t("auth.resetPwd") }}</t-button>
          <t-button variant="outline" size="small" :disabled="accountBusy" @click="toggleAccount(item)">{{ item.disabled ? t("auth.enable") : t("auth.disable") }}</t-button>
        </div>
      </div>
    </section>
    <section class="card" id="casdoor" v-if="isAdmin">
      <h2>{{ t("settings.casdoorTitle") }}</h2>
      <p class="muted">{{ t("settings.casdoorHint") }}</p>
      <p v-if="casdoor">
        <span class="status-pill" :class="casdoor.running ? 'ok' : ''">{{ casdoor.running ? t("settings.casdoorRunning") : (casdoor.installed ? t("settings.casdoorStopped") : t("settings.casdoorMissing")) }}</span>
        <span class="muted" style="margin-left: 8px">{{ t("settings.casdoorOrg", { org: casdoor.organization || "qianmu", app: casdoor.application || "app-qianmu", port: casdoor.port || 8000 }) }}</span>
      </p>
      <p v-if="casdoor" class="muted" style="font-size: 12px">{{ t("settings.casdoorDb", { path: casdoor.db || "data/casdoor.db" }) }}</p>
      <div v-if="casdoor?.running" class="row" style="margin-top: 8px">
        <a class="btn secondary" :href="casdoor.base_url || 'http://127.0.0.1:8000'" target="_blank" rel="noreferrer">{{ t("settings.casdoorOpen") }}</a>
        <t-button theme="default" variant="outline" type="button" @click="showCasdoorFrame = !showCasdoorFrame">{{ showCasdoorFrame ? t("settings.casdoorEmbedHide") : t("settings.casdoorEmbed") }}</t-button>
        <t-button theme="default" variant="outline" type="button" @click="loadCasdoor">{{ t("common.refresh") }}</t-button>
      </div>
      <p v-if="showCasdoorFrame && casdoor?.running" class="muted" style="font-size: 12px; margin-top: 8px">{{ t("settings.casdoorEmbedHint") }}</p>
      <iframe
        v-if="showCasdoorFrame && casdoor?.running"
        :src="casdoor.base_url || 'http://127.0.0.1:8000'"
        :title="t('settings.casdoorTitle')"
        style="width: 100%; height: 620px; border: 1px solid #dcd6c8; border-radius: 12px; margin-top: 8px; background: #fff"
      ></iframe>
    </section>
    <section class="card" id="mypassword">
      <h2>{{ t("auth.changeTitle") }}</h2>
      <div class="row" style="align-items: flex-end">
        <div>
          <label>{{ t("auth.oldPassword") }}</label>
          <t-input v-model="pwdForm.old" type="password" style="width: 200px" />
        </div>
        <div>
          <label>{{ t("auth.newPassword") }}</label>
          <t-input v-model="pwdForm.new" type="password" :placeholder="t('auth.passwordPh')" style="width: 200px" />
        </div>
        <t-button :disabled="pwdBusy || !pwdForm.old || pwdForm.new.length < 4" @click="changePassword">{{ t("auth.changeBtn") }}</t-button>
      </div>
      <p v-if="pwdMessage" class="muted">{{ pwdMessage }}</p>
    </section>
    <section class="card" id="usage">
      <h2>{{ t("settings.usageTitle") }}</h2>
      <p class="muted">{{ t("settings.usageHint") }}</p>
      <div class="row" style="margin-top: 8px">
        <router-link class="btn secondary" to="/usage">{{ t("settings.usageOpen") }}</router-link>
      </div>
    </section>
    <section class="card" id="entries">
      <h2>{{ t("settings.entriesTitle") }}</h2>
      <p class="muted">{{ t("settings.entriesHint") }}</p>
      <div class="row" style="margin-top: 8px">
        <router-link v-if="isAdmin" class="btn secondary" to="/models">{{ t("nav.models") }}</router-link>
        <router-link class="btn secondary" to="/#trash">{{ t("settings.trashLink", { n: trashCount }) }}</router-link>
        <router-link class="btn secondary" to="/notifications">{{ t("notify.title") }}</router-link>
        <router-link class="btn secondary" to="/ops">{{ t("ops.title") }}</router-link>
      </div>
    </section>
    <section class="card" id="env">
      <h2>{{ t("settings.envTitle") }}</h2>
      <p class="muted">{{ t("settings.envHint") }}</p>
      <div class="row" style="margin-top: 8px">
        <t-button theme="default" variant="outline" type="button" :disabled="checkingEnv" @click="runEnvCheck">
          {{ checkingEnv ? t("settings.envChecking") : t("settings.envCheck") }}
        </t-button>
      </div>
      <div v-if="envResult" style="margin-top: 10px">
        <p>
          {{ t("settings.envOverall") }}<strong>{{ envResult.ready ? t("settings.envOk") : t("settings.envMissing") }}</strong>
        </p>
        <p>Node: {{ envResult.node }}</p>
        <p>Python: {{ envResult.python }}</p>
        <p>FFmpeg: {{ envResult.ffmpeg }}</p>
        <p>Git: {{ envResult.git }}</p>
        <p>{{ t("settings.envGpu") }}: {{ envResult.gpu }}<span v-if="envResult.gpu_detail"> · {{ envResult.gpu_detail }}</span></p>
      </div>
    </section>
    <section class="card" id="backup" v-if="isAdmin">
      <h2>{{ t("settings.backupTitle") }}</h2>
      <p class="muted">{{ t("settings.backupHint") }}</p>
      <div class="row" style="margin-top: 8px; align-items: flex-end; flex-wrap: wrap">
        <t-select v-model="backupMode" style="width: 200px">
          <t-option value="full">{{ t("settings.backupModeFull") }}</t-option>
          <t-option value="quick">{{ t("settings.backupModeQuick") }}</t-option>
        </t-select>
        <t-input v-model="backupNote" :placeholder="t('settings.backupNotePh')" style="max-width: 240px" />
        <t-button theme="default" variant="outline" type="button" :disabled="backupBusy" @click="createBackup">{{ t("settings.backupCreate") }}</t-button>
        <t-button theme="default" variant="outline" type="button" @click="loadBackups">{{ t("settings.backupRefresh") }}</t-button>
      </div>
      <p class="muted" style="font-size: 12px">{{ backupMode === "quick" ? t("settings.backupQuickHint") : t("settings.backupFullHint") }}</p>
      <p class="muted">{{ backupMessage }}</p>
      <div v-if="!backups.length" class="muted">{{ t("settings.backupEmpty") }}</div>
      <div v-for="item in backups" :key="item.name" class="row" style="justify-content: space-between; gap: 12px; margin: 6px 0">
        <span>
          <strong>{{ item.name }}</strong>
          <span class="muted"> · {{ Math.max(1, Math.round(item.bytes / 1024 / 1024)) }} MB</span>
          <span v-if="item.kind === 'pre-restore'" class="muted"> · {{ t("settings.backupPre") }}</span>
          <span v-if="item.mode === 'quick' && item.kind !== 'pre-restore'" class="muted"> · {{ t("settings.backupQuickTag") }}</span>
          <span v-if="item.note" class="muted"> · {{ item.note }}</span>
          <span v-if="item.created_at" class="muted"> · {{ item.created_at }}</span>
        </span>
        <div class="row" style="flex-wrap: nowrap">
          <t-button theme="default" variant="outline" type="button" :disabled="backupBusy" @click="verifyBackup(item.name)">{{ t("settings.backupVerify") }}</t-button>
          <t-button theme="default" variant="outline" type="button" :disabled="backupBusy" @click="restoreBackup(item.name)">{{ t("settings.backupRestore") }}</t-button>
        </div>
      </div>
    </section>
    <section class="card" id="fonts">
      <h2>{{ t("settings.fontsTitle") }}</h2>
      <p class="muted">{{ t("settings.fontsHint") }}</p>
      <div v-for="item in fontItems" :key="item.id" style="margin: 6px 0">
        <strong>{{ item.name }}</strong>
        <span class="muted"> · {{ item.uses }} · {{ item.license }}</span>
        <span v-if="!item.installed" class="muted"> · {{ t("settings.fontMissing") }}</span>
        <a :href="fontUrl(item)" target="_blank" rel="noreferrer" class="muted" style="margin-left: 8px">{{ t("settings.fontLicense") }}</a>
      </div>
      <h3>{{ t("settings.localFontsTitle") }}</h3>
      <p class="muted" style="font-size: 12px">{{ t("settings.localFontNote") }}</p>
      <div v-for="item in localFonts" :key="'local-' + item.id" style="margin: 6px 0">
        <strong>{{ item.name }}</strong>
        <span class="status-pill" :class="item.installed ? 'ok' : ''" style="margin-left: 6px">{{ item.installed ? t("settings.localFontYes") : t("settings.localFontNo") }}</span>
        <span class="muted"> · {{ item.license }}</span>
        <span v-if="item.installed && item.files?.length" class="muted"> · {{ item.files.join("、") }}</span>
      </div>
    </section>
    <section class="card" id="wm">
      <h2>{{ t("settings.wmTitle") }}</h2>
      <p class="muted">{{ t("settings.wmHint") }}</p>
      <div v-if="!watermarks.length" class="muted">{{ t("settings.wmEmpty") }}</div>
      <div v-for="item in watermarks" :key="item.id" class="row" style="justify-content: space-between; margin: 6px 0">
        <t-radio :checked="selected === item.id" @change="chooseWatermark(item.id)">
          <span>
            <strong>{{ item.name }}</strong>
            <span class="muted"> · {{ item.kind === "image" ? t("settings.wmImage") : t("settings.wmText") }}</span>
            <span v-if="item.text" class="muted"> · {{ item.text }}</span>
          </span>
        </t-radio>
        <t-button theme="default" variant="outline" type="button" @click="removeWatermark(item.id)">{{ t("common.delete") }}</t-button>
      </div>
      <div class="row" style="margin-top: 8px">
        <t-button theme="default" variant="outline" type="button" :disabled="!selected" @click="chooseWatermark('')">{{ t("settings.wmUnselect") }}</t-button>
      </div>
      <h3>{{ t("settings.wmAddText") }}</h3>
      <div class="row">
        <t-input v-model="textName" :placeholder="t('settings.wmNamePh')" style="max-width: 220px" />
        <t-input v-model="textValue" :placeholder="t('settings.wmValuePh')" style="max-width: 260px" />
        <t-button theme="default" variant="outline" type="button" @click="addTextWatermark">{{ t("settings.wmAddTextBtn") }}</t-button>
      </div>
      <h3>{{ t("settings.wmAddImage") }}</h3>
      <div class="row">
        <t-input v-model="imageName" :placeholder="t('settings.wmImageNamePh')" style="max-width: 220px" />
        <input type="file" accept="image/png,image/jpeg,image/webp" @change="onImageFile" style="max-width: 260px" />
        <t-button theme="default" variant="outline" type="button" :disabled="!imageFile" @click="addImageWatermark">{{ t("settings.wmAddImageBtn") }}</t-button>
      </div>
      <p class="muted">{{ watermarkMessage }}</p>
    </section>
    <section class="card" id="agent">
      <h2>{{ t("settings.agentTitle") }}</h2>
      <p class="muted">{{ t("settings.agentHint") }}</p>
      <p>{{ t("settings.agentAccount") }}: {{ agentAccount || "local" }}</p>
      <p>{{ t("settings.agentMask") }}: {{ agentMasked || t("settings.agentNotCreated") }}</p>
      <div class="row" style="margin-top: 12px">
        <t-button theme="default" variant="outline" @click="regenKey">{{ t("settings.agentRegen") }}</t-button>
      </div>
      <p class="muted">{{ keyMessage }}</p>
    </section>
    <section class="card" id="service" v-if="isAdmin">
      <h2>{{ t("settings.serviceTitle") }}</h2>
      <p class="muted">{{ t("settings.serviceHint") }}</p>
      <div style="margin-top: 8px">
        <div v-for="item in services" :key="'svc-' + item.id" class="list-row">
          <div class="list-row-main">
            <strong>{{ item.name }}</strong>
            <span class="muted"> · {{ item.note }} · {{ item.port }}</span>
          </div>
          <div class="row" style="flex-wrap: nowrap; gap: 8px">
            <span class="status-pill" :class="item.running ? 'ok' : ''">{{ item.running ? t("settings.svcRunning") : (item.installed ? t("settings.svcStopped") : t("settings.svcMissing")) }}</span>
            <t-button v-if="item.startable && !item.running" theme="default" variant="outline" size="small" type="button" :disabled="serviceBusy" @click="startService(item.id)">{{ t("settings.svcStart") }}</t-button>
          </div>
        </div>
      </div>
      <div class="row" style="margin-top: 8px">
        <t-button theme="default" variant="outline" type="button" :disabled="serviceBusy" @click="loadServices">{{ t("common.refresh") }}</t-button>
        <t-button theme="default" variant="outline" type="button" :disabled="serviceBusy" @click="restartService">{{ t("settings.serviceRestart") }}</t-button>
        <t-button theme="default" variant="outline" type="button" :disabled="serviceBusy" @click="stopService">{{ t("settings.serviceStop") }}</t-button>
      </div>
      <p class="muted">{{ serviceMessage }}</p>
    </section>
    <section class="card" id="disk" v-if="isAdmin">
      <h2>{{ t("settings.diskTitle") }}</h2>
      <p>{{ t("settings.diskFree", { n: diskFree }) }}</p>
      <p class="muted">{{ diskSuggest }}</p>
      <div v-if="cacheItems.length" style="margin-top: 10px">
        <div class="muted" style="font-size: 12px">{{ t("settings.cacheListTitle", { mb: cacheTotalMb }) }}</div>
        <div v-for="item in cacheItems" :key="'cache-' + item.id" class="muted" style="font-size: 12px">
          {{ item.label }} · {{ item.path }} · {{ item.bytes > 0 ? Math.round(item.bytes / 1024 / 1024 * 10) / 10 + " MB" : t("settings.cacheEmpty") }}
        </div>
      </div>
      <div v-if="cacheKeep.length" style="margin-top: 8px">
        <div v-for="item in cacheKeep" :key="'keep-' + item.path" class="muted" style="font-size: 12px">
          {{ t("settings.cacheKeep", { label: item.label, path: item.path, mb: Math.round(item.bytes / 1024 / 1024) }) }}
        </div>
      </div>
      <div class="row" style="margin-top: 12px">
        <t-button theme="default" variant="outline" :disabled="cleanupBusy" @click="cleanup">{{ cleanupBusy ? t("common.loading") : t("settings.cleanup") }}</t-button>
        <t-button theme="default" variant="outline" :disabled="cleanupBusy" @click="loadCache">{{ t("common.refresh") }}</t-button>
      </div>
      <p class="muted">{{ cleanupMessage }}</p>
    </section>
    <section class="card" id="habits">
      <h2>{{ t("settings.habitsTitle") }}</h2>
      <p class="muted">{{ t("settings.habitsHint") }}</p>
      <p v-if="!habits.length" class="muted">{{ t("settings.habitsEmpty") }}</p>
      <div v-for="item in habits" :key="item.id" class="card">
        <div>{{ item.pattern }} · {{ t("settings.habitsTimes", { n: item.count }) }}</div>
        <t-input v-model="item.note" />
        <div class="row" style="margin-top: 8px">
          <t-button theme="default" variant="outline" @click="saveHabit(item)">{{ t("settings.habitsSave") }}</t-button>
          <t-button theme="default" variant="outline" @click="removeHabit(item.id)">{{ t("common.delete") }}</t-button>
        </div>
      </div>
    </section>
      <t-dialog
      v-model:visible="resetOpen"
      attach="body"
      :header="t('auth.resetPwdTitle', { name: resetTarget?.username || '' })"
      :confirm-btn="{ content: t('common.save'), theme: 'primary' }"
      :cancel-btn="{ content: t('common.cancel'), theme: 'default', variant: 'outline' }"
      @confirm="submitReset"
    >
      <label>{{ t("auth.newPassword") }}</label>
      <t-input v-model="resetInput" type="password" :placeholder="t('auth.resetPwdPh')" />
    </t-dialog>
  </main>
</template>

<script setup lang="ts">
import { computed, nextTick, onMounted, reactive, ref, watch } from "vue";
import { useRoute } from "vue-router";
import { api } from "../api/client";
import { setLanguage, t } from "../i18n";
import { confirmDialog } from "../ui";

const postizConsoleUrl = computed(
  () => postizStatus.value?.url || postizConfig.value?.base_url || postizBaseUrl.value || "http://127.0.0.1:4007",
);

const route = useRoute();
const language = ref("zh-CN");
const costLimit = ref("");
const message = ref("");
const outputDir = ref("outputs/");
const listenHost = ref("127.0.0.1");
const settingsState = reactive<{ listen_host_active?: string; lan_urls?: string[] }>({});
const outputDirResolved = ref("outputs/");
const defaultAspect = ref("16:9");
const defaultPlatforms = ref<string[]>(["16:9", "9:16", "1:1", "4:3", "3:4"]);
const allowedAspects = ref<string[]>(["16:9", "9:16", "1:1", "4:3", "3:4", "21:9"]);
const trashRetentionDays = ref(30);
const trashCount = ref(0);
const checkingEnv = ref(false);
const envResult = ref<{
  ready?: boolean;
  node?: string;
  python?: string;
  ffmpeg?: string;
  git?: string;
  gpu?: string;
  gpu_detail?: string;
} | null>(null);
const backups = ref<{ name: string; bytes: number; created_at?: string; note?: string; kind?: string; mode?: string }[]>([]);
const backupNote = ref("");
const backupMode = ref("full");
const backupBusy = ref(false);
const backupMessage = ref("");
const passwordIsDefault = ref(false);
const services = ref<{ id: string; name: string; port: number; installed: boolean; running: boolean; startable: boolean; note: string }[]>([]);
const cacheItems = ref<{ id: string; label: string; path: string; bytes: number; exists: boolean }[]>([]);
const cacheKeep = ref<{ path: string; label: string; bytes: number; exists: boolean }[]>([]);
const cacheTotalMb = ref(0);
const cleanupBusy = ref(false);
const fontItems = ref<
  { id: string; name: string; uses: string; license: string; installed: boolean; license_exists: boolean; license_file: string; license_text: string; notice_text: string }[]
>([]);
const localFonts = ref<{ id: string; name: string; license: string; source: string; note: string; installed: boolean; files: string[] }[]>([]);
const habits = ref<{ id: number; pattern: string; count: number; note: string }[]>([]);
const agentAccount = ref("");
const agentMasked = ref("");
const keyMessage = ref("");
const diskFree = ref(0);
const diskSuggest = ref("");
const cleanupMessage = ref("");
const serviceBusy = ref(false);
const serviceMessage = ref("");
const isAdmin = ref(false);
type AccountItem = { id: string; username: string; role: string; disabled: boolean; created_at: string };
const accounts = ref<AccountItem[]>([]);
const accountBusy = ref(false);
const accountMessage = ref("");
const newAccount = reactive({ username: "", password: "", role: "user" });
const pwdForm = reactive({ old: "", new: "" });
const pwdBusy = ref(false);
const pwdMessage = ref("");
const resetTarget = ref<AccountItem | null>(null);
const resetOpen = ref(false);
const resetInput = ref("");
const showCasdoorFrame = ref(false);
const casdoor = ref<{
  installed?: boolean;
  running?: boolean;
  version?: string;
  base_url?: string;
  port?: number;
  organization?: string;
  application?: string;
  db?: string;
  db_exists?: boolean;
} | null>(null);

async function loadCasdoor() {
  try {
    casdoor.value = await api("/api/casdoor/status");
  } catch {
    casdoor.value = null;
  }
}
const postizStatus = ref<{
  installed?: boolean;
  running?: boolean;
  reachable?: boolean;
  url?: string;
  data_dir?: string;
  license?: string;
  repo?: string;
  postgres?: string;
  redis?: string;
  temporal?: string;
} | null>(null);
const postizInstall = ref<{ state?: string; error?: string } | null>(null);
const postizConfig = ref<{ base_url?: string; api_key_masked?: string; has_key?: boolean } | null>(null);
const postizBaseUrl = ref("http://127.0.0.1:4007");
const postizKey = ref("");
const postizBusy = ref(false);
const postizMessage = ref("");
type StatusSummary = {
  env?: { ready?: boolean; gpu?: string; gpu_detail?: string };
  disk?: { free_mb?: number };
  cost_limit?: number | null;
  local_url?: string;
  lan_urls?: string[];
  public_note?: string;
  gpu_in_use?: boolean | null;
  gpu_detail?: string;
  usable_models?: number;
};
const status = ref<StatusSummary | null>(null);
const gpuText = computed(() => {
  if (!status.value) return "";
  if (status.value.gpu_in_use === true) return t("top.gpuBusy");
  if (status.value.gpu_in_use === false) return t("top.gpuIdle");
  return t("top.gpuNone");
});
async function loadStatus() {
  try {
    status.value = await api<StatusSummary>("/api/status");
  } catch {
    /* 状态摘要失败不挡住设置页 */
  }
}
const watermarks = ref<{ id: string; name: string; kind: string; text?: string }[]>([]);
const selected = ref("");
const textName = ref("");
const textValue = ref("");
const imageName = ref("");
const imageFile = ref<File | null>(null);
const watermarkMessage = ref("");

type SettingsData = {
  language?: string;
  watermark_text?: string;
  cost_limit?: number | null;
  output_dir?: string;
  output_dir_resolved?: string;
  default_aspect?: string;
  default_platforms?: string[];
  allowed_aspects?: string[];
  trash_retention_days?: number;
  trash_count?: number;
  agent_key?: { account?: string; key_masked?: string };
  disk?: { free_mb?: number; suggest?: string };
  listen_host?: string;
  listen_host_active?: string;
  lan_urls?: string[];
};

async function loadSettings() {
  const data = await api<SettingsData>("/api/settings");
  language.value = data.language === "en" || data.language === "en-US" ? "en" : "zh-CN";
  setLanguage(language.value);
  costLimit.value = data.cost_limit == null ? "" : String(data.cost_limit);
  outputDir.value = data.output_dir || "outputs";
  outputDirResolved.value = data.output_dir_resolved || "outputs/";
  listenHost.value = data.listen_host || "127.0.0.1";
  settingsState.listen_host_active = data.listen_host_active || "127.0.0.1";
  settingsState.lan_urls = data.lan_urls || [];
  allowedAspects.value = data.allowed_aspects || allowedAspects.value;
  defaultAspect.value = data.default_aspect || "16:9";
  defaultPlatforms.value = data.default_platforms?.length ? data.default_platforms : ["16:9", "9:16", "1:1", "4:3", "3:4"];
  trashRetentionDays.value = data.trash_retention_days ?? 30;
  trashCount.value = data.trash_count || 0;
  agentAccount.value = data.agent_key?.account || "local";
  agentMasked.value = data.agent_key?.key_masked || "";
  diskFree.value = data.disk?.free_mb || 0;
  diskSuggest.value = data.disk?.suggest || "";
}

async function runEnvCheck() {
  checkingEnv.value = true;
  try {
    envResult.value = await api("/api/env");
  } catch (err) {
    envResult.value = null;
    message.value = err instanceof Error ? err.message : t("error.requestFailed");
  } finally {
    checkingEnv.value = false;
  }
}

async function loadBackups() {
  try {
    const data = await api<{ items: typeof backups.value }>("/api/backups");
    backups.value = data.items || [];
  } catch (err) {
    backupMessage.value = err instanceof Error ? err.message : t("error.requestFailed");
  }
}

async function loadFonts() {
  try {
    const data = await api<{ items: typeof fontItems.value; local_only_status?: typeof localFonts.value }>("/api/fonts");
    fontItems.value = data.items || [];
    localFonts.value = data.local_only_status || [];
  } catch {
    fontItems.value = [];
    localFonts.value = [];
  }
}

function fontUrl(item: { id: string; license_file: string; license_exists: boolean; license_text: string; notice_text: string }) {
  const text = `${t("settings.fontCopyright")}:\n${item.notice_text || t("settings.fontSeeLicense")}\n\n${t("settings.fontLicenseFull")}:\n${item.license_text || t("settings.fontMissingLicense")}`;
  return URL.createObjectURL(new Blob([text], { type: "text/plain;charset=utf-8" }));
}

async function createBackup() {
  backupBusy.value = true;
  backupMessage.value = t("settings.backupCreating");
  try {
    const data = await api<{ scheduled?: boolean; note?: string }>("/api/backups", {
      method: "POST",
      body: JSON.stringify({ note: backupNote.value, mode: backupMode.value }),
    });
    backupMessage.value = data.note || t("settings.backupStarted");
    backupNote.value = "";
  } catch (err) {
    backupMessage.value = err instanceof Error ? err.message : t("error.requestFailed");
  } finally {
    backupBusy.value = false;
  }
}

async function verifyBackup(name: string) {
  backupBusy.value = true;
  backupMessage.value = t("settings.backupVerifying");
  try {
    const data = await api<{ ok: boolean; note?: string; entries?: number }>(`/api/backups/${encodeURIComponent(name)}/verify`, { method: "POST" });
    backupMessage.value = data.ok ? t("settings.backupVerified", { name, n: data.entries || 0 }) : (data.note || t("error.requestFailed"));
  } catch (err) {
    backupMessage.value = err instanceof Error ? err.message : t("error.requestFailed");
  } finally {
    backupBusy.value = false;
  }
}

async function loadServices() {
  if (!isAdmin.value) return;
  try {
    const data = await api<{ items: typeof services.value }>("/api/services/status");
    services.value = data.items || [];
  } catch {
    services.value = [];
  }
}

async function startService(id: string) {
  serviceBusy.value = true;
  serviceMessage.value = t("settings.svcStarting");
  try {
    const data = await api<{ note?: string; services?: typeof services.value }>(`/api/services/${encodeURIComponent(id)}/start`, { method: "POST" });
    if (data.services?.length) services.value = data.services;
    serviceMessage.value = data.note || t("settings.svcStarted");
  } catch (err) {
    serviceMessage.value = err instanceof Error ? err.message : t("error.requestFailed");
  } finally {
    serviceBusy.value = false;
  }
}

async function loadCache() {
  if (!isAdmin.value) return;
  try {
    const data = await api<{ items: typeof cacheItems.value; total_bytes: number; keep: typeof cacheKeep.value }>("/api/maintenance/cache");
    cacheItems.value = data.items || [];
    cacheKeep.value = data.keep || [];
    cacheTotalMb.value = Math.round((data.total_bytes || 0) / 1024 / 1024 * 10) / 10;
  } catch {
    cacheItems.value = [];
  }
}

async function restoreBackup(name: string) {
  if (!(await confirmDialog({ body: t("settings.restoreConfirm", { name }), danger: true }))) return;
  backupBusy.value = true;
  backupMessage.value = t("settings.restoreStarting");
  try {
    const data = await api<{ scheduled?: boolean; note?: string }>(`/api/backups/${encodeURIComponent(name)}/restore`, {
      method: "POST",
    });
    backupMessage.value = data.note || t("settings.restoreStarted");
  } catch (err) {
    backupMessage.value = err instanceof Error ? err.message : t("error.requestFailed");
  } finally {
    backupBusy.value = false;
  }
}

async function loadWatermarks() {
  const data = await api<{ items: { id: string; name: string; kind: string; text?: string }[]; selected: string }>(
    "/api/watermarks",
  );
  watermarks.value = data.items || [];
  selected.value = data.selected || "";
}

function readDataUrl(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result || ""));
    reader.onerror = () => reject(new Error(t("error.requestFailed")));
    reader.readAsDataURL(file);
  });
}

async function chooseWatermark(id: string) {
  try {
    const data = await api<{ items: { id: string; name: string; kind: string; text?: string }[]; selected: string }>(
      "/api/watermarks/select",
      { method: "POST", body: JSON.stringify({ id }) },
    );
    watermarks.value = data.items || [];
    selected.value = data.selected || "";
    watermarkMessage.value = id ? t("settings.wmSelected") : t("settings.wmUnselected");
  } catch (err) {
    watermarkMessage.value = err instanceof Error ? err.message : t("error.requestFailed");
  }
}

async function addTextWatermark() {
  if (!textValue.value.trim()) {
    watermarkMessage.value = t("settings.wmNeedText");
    return;
  }
  try {
    const data = await api<{ items: { id: string; name: string; kind: string; text?: string }[]; selected: string }>(
      "/api/watermarks",
      { method: "POST", body: JSON.stringify({ name: textName.value, kind: "text", text: textValue.value }) },
    );
    watermarks.value = data.items || [];
    selected.value = data.selected || "";
    textName.value = "";
    textValue.value = "";
    watermarkMessage.value = t("settings.wmAdded");
  } catch (err) {
    watermarkMessage.value = err instanceof Error ? err.message : t("error.requestFailed");
  }
}

function onImageFile(event: Event) {
  const input = event.target as HTMLInputElement;
  imageFile.value = input.files?.[0] || null;
}

async function addImageWatermark() {
  if (!imageFile.value) return;
  try {
    const dataUrl = await readDataUrl(imageFile.value);
    const data = await api<{ items: { id: string; name: string; kind: string; text?: string }[]; selected: string }>(
      "/api/watermarks",
      { method: "POST", body: JSON.stringify({ name: imageName.value, kind: "image", image: dataUrl }) },
    );
    watermarks.value = data.items || [];
    selected.value = data.selected || "";
    imageName.value = "";
    imageFile.value = null;
    watermarkMessage.value = t("settings.wmAdded");
  } catch (err) {
    watermarkMessage.value = err instanceof Error ? err.message : t("error.requestFailed");
  }
}

async function removeWatermark(id: string) {
  try {
    const data = await api<{ items: { id: string; name: string; kind: string; text?: string }[]; selected: string }>(
      `/api/watermarks/${id}`,
      { method: "DELETE" },
    );
    watermarks.value = data.items || [];
    selected.value = data.selected || "";
    watermarkMessage.value = t("settings.wmRemoved");
  } catch (err) {
    watermarkMessage.value = err instanceof Error ? err.message : t("error.requestFailed");
  }
}

onMounted(async () => {
  await loadMe();
  await loadSettings();
  await loadWatermarks();
  await loadFonts();
  void loadStatus();
  if (isAdmin.value) {
    await Promise.all([loadBackups(), loadPostiz(), loadAccounts(), loadCasdoor(), loadServices(), loadCache()]);
  }
  habits.value = await api("/api/habits");
  void scrollToHash();
});

async function scrollToHash() {
  if (String(route.hash || "") !== "#postiz") return;
  await nextTick();
  document.getElementById("postiz")?.scrollIntoView({ behavior: "smooth", block: "start" });
}

watch(
  () => route.hash,
  () => {
    void scrollToHash();
  },
);

async function saveHabit(item: { id: number; note: string }) {
  await api("/api/habits/" + item.id, { method: "POST", body: JSON.stringify({ note: item.note || "" }) });
  habits.value = await api("/api/habits");
}

async function removeHabit(id: number) {
  await api("/api/habits/" + id, { method: "DELETE" });
  habits.value = await api("/api/habits");
}

async function loadMe() {
  try {
    const data = await api<{ authenticated?: boolean; password_is_default?: boolean; account?: { role?: string } }>("/api/auth/me");
    isAdmin.value = data.account?.role === "admin";
    passwordIsDefault.value = Boolean(data.password_is_default) && isAdmin.value;
  } catch {
    isAdmin.value = false;
  }
}

async function loadAccounts() {
  if (!isAdmin.value) return;
  try {
    const data = await api<{ items: AccountItem[] }>("/api/accounts");
    accounts.value = data.items || [];
  } catch {
    accounts.value = [];
  }
}

async function addAccount() {
  accountBusy.value = true;
  accountMessage.value = "";
  try {
    const data = await api<{ items: AccountItem[] }>("/api/accounts", {
      method: "POST",
      body: JSON.stringify(newAccount),
    });
    accounts.value = data.items || [];
    newAccount.username = "";
    newAccount.password = "";
    accountMessage.value = t("auth.accountCreated");
  } catch (err) {
    accountMessage.value = err instanceof Error ? err.message : t("error.requestFailed");
  } finally {
    accountBusy.value = false;
  }
}

async function toggleAccount(item: AccountItem) {
  accountBusy.value = true;
  accountMessage.value = "";
  try {
    const data = await api<{ items: AccountItem[] }>(`/api/accounts/${encodeURIComponent(item.id)}/disable`, {
      method: "POST",
      body: JSON.stringify({ disabled: !item.disabled }),
    });
    accounts.value = data.items || [];
    accountMessage.value = t("auth.accountUpdated");
  } catch (err) {
    accountMessage.value = err instanceof Error ? err.message : t("error.requestFailed");
  } finally {
    accountBusy.value = false;
  }
}

function roleText(role: string) {
  if (role === "admin") return t("auth.roleAdmin");
  if (role === "reviewer") return t("auth.roleReviewer");
  return t("auth.roleUser");
}

function openReset(item: AccountItem) {
  resetTarget.value = item;
  resetInput.value = "";
  resetOpen.value = true;
}

async function submitReset() {
  if (!resetTarget.value || resetInput.value.length < 4) return;
  try {
    await api(`/api/accounts/${encodeURIComponent(resetTarget.value.id)}/password`, {
      method: "POST",
      body: JSON.stringify({ password: resetInput.value }),
    });
    accountMessage.value = t("auth.passwordReset");
    resetOpen.value = false;
    await loadAccounts();
  } catch (err) {
    accountMessage.value = err instanceof Error ? err.message : t("error.requestFailed");
  }
}

async function changePassword() {
  pwdBusy.value = true;
  pwdMessage.value = "";
  try {
    await api("/api/auth/password", {
      method: "POST",
      body: JSON.stringify({ old_password: pwdForm.old, new_password: pwdForm.new }),
    });
    pwdForm.old = "";
    pwdForm.new = "";
    pwdMessage.value = t("auth.changed");
  } catch (err) {
    pwdMessage.value = err instanceof Error ? err.message : t("error.requestFailed");
  } finally {
    pwdBusy.value = false;
  }
}

async function save() {
  const limit = costLimit.value.trim();
  try {
    const saved = await api<SettingsData>("/api/settings", {
      method: "POST",
      body: JSON.stringify({
        language: language.value,
        cost_limit: limit === "" ? null : Number(limit),
        output_dir: outputDir.value,
        default_aspect: defaultAspect.value,
        default_platforms: defaultPlatforms.value,
        trash_retention_days: Number(trashRetentionDays.value || 0),
        ...(isAdmin.value ? { listen_host: listenHost.value } : {}),
      }),
    });
    outputDirResolved.value = saved.output_dir_resolved || outputDirResolved.value;
    settingsState.listen_host_active = saved.listen_host_active || settingsState.listen_host_active;
    outputDir.value = saved.output_dir || outputDir.value;
    trashCount.value = saved.trash_count || 0;
    setLanguage(language.value);
    message.value = t("settings.saved");
  } catch (err) {
    message.value = err instanceof Error ? err.message : t("error.requestFailed");
  }
}

async function regenKey() {
  const data = await api<{ key_masked?: string; account?: string }>("/api/settings/agent-key", { method: "POST" });
  agentMasked.value = data.key_masked || "";
  agentAccount.value = data.account || agentAccount.value;
  keyMessage.value = t("settings.agentRegenDone");
}

async function loadPostiz() {
  try {
    const data = await api<{
      status: typeof postizStatus.value;
      config: typeof postizConfig.value;
      install: typeof postizInstall.value;
    }>("/api/postiz/status");
    postizStatus.value = data.status || null;
    postizConfig.value = data.config || null;
    postizInstall.value = data.install || null;
    postizBaseUrl.value = data.config?.base_url || data.status?.url || "http://127.0.0.1:4007";
  } catch (err) {
    postizMessage.value = err instanceof Error ? err.message : t("error.requestFailed");
  }
}

async function postizAction(kind: "install" | "start" | "stop") {
  if (kind === "stop" && !(await confirmDialog({ body: t("postiz.confirmStop"), danger: true }))) return;
  postizBusy.value = true;
  postizMessage.value = "";
  try {
    let data: { note?: string } = {};
    if (kind === "install") data = await api("/api/postiz/install", { method: "POST" });
    else if (kind === "start") data = await api("/api/postiz/start", { method: "POST" });
    else data = await api("/api/postiz/stop", { method: "POST" });
    postizMessage.value = data.note || t("postiz.actionDone");
    await loadPostiz();
  } catch (err) {
    postizMessage.value = err instanceof Error ? err.message : t("error.requestFailed");
  } finally {
    postizBusy.value = false;
  }
}

async function savePostizConfig() {
  postizBusy.value = true;
  postizMessage.value = "";
  try {
    const body: Record<string, unknown> = { base_url: postizBaseUrl.value };
    if (postizKey.value.trim()) body.api_key = postizKey.value.trim();
    const data = await api<{ config: typeof postizConfig.value }>("/api/postiz/config", {
      method: "POST",
      body: JSON.stringify(body),
    });
    postizConfig.value = data.config || null;
    postizKey.value = "";
    postizMessage.value = t("postiz.configSaved");
    await loadPostiz();
  } catch (err) {
    postizMessage.value = err instanceof Error ? err.message : t("error.requestFailed");
  } finally {
    postizBusy.value = false;
  }
}

async function testPostiz() {
  postizBusy.value = true;
  postizMessage.value = "";
  try {
    const data = await api<{ ok: boolean; error?: string; integrations?: { name?: string }[] }>("/api/postiz/test", { method: "POST" });
    postizMessage.value = data.ok
      ? t("postiz.testOk", { n: data.integrations?.length || 0 })
      : t("postiz.testFail", { error: data.error || "" });
  } catch (err) {
    postizMessage.value = err instanceof Error ? err.message : t("error.requestFailed");
  } finally {
    postizBusy.value = false;
  }
}

async function stopService() {
  if (!(await confirmDialog({ body: t("settings.serviceStopConfirm"), danger: true }))) return;
  serviceBusy.value = true;
  try {
    const data = await api<{ note?: string }>("/api/settings/stop-service", { method: "POST" });
    serviceMessage.value = data.note || t("settings.serviceStopped");
  } catch (err) {
    serviceMessage.value = err instanceof Error ? err.message : t("error.requestFailed");
  } finally {
    serviceBusy.value = false;
  }
}

async function restartService() {
  if (!(await confirmDialog({ body: t("settings.serviceRestartConfirm") }))) return;
  serviceBusy.value = true;
  try {
    const data = await api<{ note?: string }>("/api/settings/restart-service", { method: "POST" });
    serviceMessage.value = data.note || t("settings.serviceRestarting");
  } catch (err) {
    serviceMessage.value = err instanceof Error ? err.message : t("error.requestFailed");
  } finally {
    serviceBusy.value = false;
  }
}

async function cleanup() {
  cleanupBusy.value = true;
  cleanupMessage.value = "";
  try {
    const data = await api<{ note?: string; freed_bytes?: number; status?: { items: typeof cacheItems.value; total_bytes: number; keep: typeof cacheKeep.value } }>("/api/maintenance/cleanup", { method: "POST" });
    cleanupMessage.value = data.note || t("settings.cleanupDone");
    if (data.status) {
      cacheItems.value = data.status.items || [];
      cacheKeep.value = data.status.keep || [];
      cacheTotalMb.value = Math.round((data.status.total_bytes || 0) / 1024 / 1024 * 10) / 10;
    }
  } catch (err) {
    cleanupMessage.value = err instanceof Error ? err.message : t("error.requestFailed");
  } finally {
    cleanupBusy.value = false;
  }
}
</script>
