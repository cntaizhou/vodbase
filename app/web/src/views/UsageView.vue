<template>
  <main class="page">
    <section class="card">
      <div class="row" style="justify-content: space-between">
        <h1>用量与费用</h1>
        <div class="row">
          <button class="secondary" type="button" @click="load">刷新</button>
          <router-link class="btn secondary" to="/settings">回设置</router-link>
        </div>
      </div>
      <p class="muted">{{ data?.note || "这是本机用量汇总和费用估算，不是账单。价格待核对或按量计费的模型只记调用次数，不写金额。" }}</p>
      <p v-if="error" class="muted">{{ error }}</p>
      <div class="grid four" v-if="data">
        <div class="card">
          <div class="muted">调用次数</div>
          <strong>{{ data.totals.calls }}</strong>
          <div class="muted">成功 {{ data.totals.ok }} · 失败 {{ data.totals.failed }}</div>
        </div>
        <div class="card">
          <div class="muted">总耗时</div>
          <strong>{{ data.totals.elapsed_seconds }} 秒</strong>
          <div class="muted">{{ data.totals.elapsed_ms }} 毫秒</div>
        </div>
        <div class="card">
          <div class="muted">费用估算（元）</div>
          <strong>{{ data.totals.known_yuan }}</strong>
          <div class="muted">按已核对单价的成功调用估算</div>
        </div>
        <div class="card">
          <div class="muted">只记次数的调用</div>
          <strong>{{ data.totals.unknown_calls }}</strong>
          <div class="muted">价格待核对或按量计费</div>
        </div>
      </div>
    </section>

    <section class="card">
      <h2>按项目汇总</h2>
      <p class="muted">调用次数、成功与失败、耗时和费用估算按作品汇总。点「明细」查看这部作品各模型的用量。</p>
      <p v-if="!data || !data.projects.length" class="muted">还没有调用记录。</p>
      <div v-else class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>作品</th>
              <th>调用</th>
              <th>成功</th>
              <th>失败</th>
              <th>耗时（秒）</th>
              <th>费用估算（元）</th>
              <th>只记次数</th>
              <th>最近调用</th>
              <th>操作</th>
            </tr>
          </thead>
          <tbody>
            <template v-for="item in data.projects" :key="item.project_id || 'unknown'">
              <tr>
                <td><strong>{{ item.project_name }}</strong></td>
                <td>{{ item.calls }}</td>
                <td>{{ item.ok }}</td>
                <td>{{ item.failed }}</td>
                <td>{{ item.elapsed_seconds }}</td>
                <td>{{ item.known_yuan }}</td>
                <td>{{ item.unknown_calls }}</td>
                <td>{{ item.last_at || "—" }}</td>
                <td>
                  <button class="secondary" type="button" @click="toggle(item.project_id)">
                    {{ openId === item.project_id ? "收起" : "明细" }}
                  </button>
                </td>
              </tr>
              <tr v-if="openId === item.project_id">
                <td colspan="9">
                  <table>
                    <thead>
                      <tr>
                        <th>模型</th>
                        <th>调用</th>
                        <th>成功</th>
                        <th>失败</th>
                        <th>耗时（秒）</th>
                        <th>单价（元/次）</th>
                        <th>费用估算（元）</th>
                        <th>价格说明</th>
                      </tr>
                    </thead>
                    <tbody>
                      <tr v-for="model in item.models" :key="model.model">
                        <td>{{ model.model }}</td>
                        <td>{{ model.calls }}</td>
                        <td>{{ model.ok }}</td>
                        <td>{{ model.failed }}</td>
                        <td>{{ Math.round((model.elapsed_ms / 1000) * 10) / 10 }}</td>
                        <td>{{ model.priced && model.unit_yuan != null ? model.unit_yuan : "只记次数" }}</td>
                        <td>{{ model.priced ? model.known_yuan : "—" }}</td>
                        <td class="muted">{{ model.price_note }}</td>
                      </tr>
                    </tbody>
                  </table>
                </td>
              </tr>
            </template>
          </tbody>
        </table>
      </div>
    </section>

    <section class="card" v-if="data && data.models.length">
      <h2>按模型和环节汇总</h2>
      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>服务商</th>
              <th>模型</th>
              <th>环节</th>
              <th>档位</th>
              <th>调用</th>
              <th>成功</th>
              <th>失败</th>
              <th>耗时（秒）</th>
              <th>费用估算（元）</th>
              <th>价格说明</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="model in data.models" :key="model.provider + model.model + model.capability + model.tier">
              <td>{{ model.provider }}</td>
              <td>{{ model.model }}</td>
              <td>{{ model.capability }}</td>
              <td>{{ model.tier }}</td>
              <td>{{ model.calls }}</td>
              <td>{{ model.ok }}</td>
              <td>{{ model.failed }}</td>
              <td>{{ Math.round((model.elapsed_ms / 1000) * 10) / 10 }}</td>
              <td>{{ model.priced ? model.known_yuan : "只记次数" }}</td>
              <td class="muted">{{ model.price_note }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <section class="card" v-if="data && data.recent.length">
      <h2>最近调用</h2>
      <p class="muted">密钥只显示已有的掩码，完整密钥不会显示。</p>
      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>时间</th>
              <th>作品</th>
              <th>模型</th>
              <th>环节</th>
              <th>阶段</th>
              <th>耗时（毫秒）</th>
              <th>结果</th>
              <th>密钥掩码</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="row in data.recent" :key="row.id">
              <td>{{ row.created_at }}</td>
              <td>{{ projectName(row.project_id) }}</td>
              <td>{{ row.model }}</td>
              <td>{{ row.capability }}</td>
              <td>{{ row.stage || "—" }}</td>
              <td>{{ row.elapsed_ms }}</td>
              <td>
                <span class="status-pill" :class="row.ok ? 'ok' : 'wait'">{{ row.ok ? "成功" : "失败" }}</span>
              </td>
              <td class="muted">{{ row.key_mask || "—" }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>
  </main>
</template>

<script setup lang="ts">
import { onMounted, ref } from "vue";
import { api } from "../api/client";

type ModelUsage = {
  model: string;
  calls: number;
  ok: number;
  failed: number;
  elapsed_ms: number;
  priced: boolean;
  unit_yuan: number | null;
  price_note: string;
  known_yuan: number;
};
type ProjectUsage = {
  project_id: string;
  project_name: string;
  calls: number;
  ok: number;
  failed: number;
  elapsed_ms: number;
  elapsed_seconds: number;
  known_yuan: number;
  unknown_calls: number;
  last_at: string;
  models: ModelUsage[];
};
type RecentUsage = {
  id: number;
  project_id: string;
  provider: string;
  model: string;
  capability: string;
  tier: string;
  stage: string;
  key_mask: string;
  elapsed_ms: number;
  ok: boolean;
  created_at: string;
};
type UsageData = {
  note: string;
  totals: { calls: number; ok: number; failed: number; elapsed_ms: number; elapsed_seconds: number; known_yuan: number; unknown_calls: number };
  projects: ProjectUsage[];
  models: (ModelUsage & { provider: string; capability: string; tier: string })[];
  recent: RecentUsage[];
};

const data = ref<UsageData | null>(null);
const error = ref("");
const openId = ref("");

function toggle(projectId: string) {
  openId.value = openId.value === projectId ? "" : projectId;
}

function projectName(pid: string) {
  if (!pid) return "未关联作品";
  return data.value?.projects.find((item) => item.project_id === pid)?.project_name || pid;
}

async function load() {
  error.value = "";
  try {
    data.value = await api<UsageData>("/api/usage");
  } catch (err) {
    error.value = err instanceof Error ? err.message : "用量没有读出来";
  }
}

onMounted(load);
</script>
