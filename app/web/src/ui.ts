import { DialogPlugin, MessagePlugin } from "tdesign-vue-next";
import { t } from "./i18n";

export function toastOk(message: string, description?: string) {
  MessagePlugin.success(description ? `${message}：${description}` : message);
}

export function toastError(message: string, description?: string) {
  MessagePlugin.error(description ? `${message}：${description}` : message);
}

export function toastInfo(message: string) {
  MessagePlugin.info(message);
}

export function toastWarn(message: string) {
  MessagePlugin.warning(message);
}

export function confirmDialog(options: {
  title?: string;
  body: string;
  confirmText?: string;
  cancelText?: string;
  danger?: boolean;
}): Promise<boolean> {
  return new Promise((resolve) => {
    let settled = false;
    const finish = (value: boolean) => {
      if (settled) return;
      settled = true;
      dialog.destroy();
      resolve(value);
    };
    const dialog = DialogPlugin.confirm({
      header: options.title || t("common.confirm"),
      body: options.body,
      theme: options.danger ? "warning" : "default",
      confirmBtn: {
        content: options.confirmText || t("common.confirm"),
        theme: options.danger ? "danger" : "primary",
        variant: "base",
      },
      cancelBtn: {
        content: options.cancelText || t("common.cancel"),
        theme: "default",
        variant: "outline",
      },
      onConfirm: () => finish(true),
      onCancel: () => finish(false),
      onClose: () => finish(false),
    });
  });
}
