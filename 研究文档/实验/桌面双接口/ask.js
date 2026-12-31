    if (api?.KKAIAsk && details()?.isScene) {
      const section = document.createElement("details");
      section.className = "scene-disclosure";
      section.innerHTML = '<summary>KKAI 场景助手（验证版）</summary>' +
        '<p class="scene-note">提问和查询到的场景数据会发送给已配置的模型。每次提问从原卡开始。</p>' +
        '<form class="scene-tree-tools"><input type="text" aria-label="场景问题" placeholder="例如，哪些镜头有视角关键帧？" required>' +
        '<button type="submit" class="scene-button" data-scene-operation>提问</button></form>' +
        '<div data-onion-literal aria-live="polite"></div>';
      panel.append(section);
      const form = section.querySelector("form");
      const input = form.querySelector("input");
      const output = section.querySelector("[aria-live]");
      const sceneId = result.id;
      function showValue(value, label) {
        const area = document.createElement("textarea");
        area.className = "scene-report scene-mono";
        area.setAttribute("aria-label", label);
        area.readOnly = true;
        area.value = value;
        output.append(area);
      }
      form.addEventListener("submit", event => {
        event.preventDefault();
        const prompt = input.value.trim();
        if (!prompt || busy) return;
        void run(async () => {
          output.textContent = "正在查询场景…";
          try {
            const reply = await api.KKAIAsk(sceneId, prompt);
            if (sceneId !== result?.id) return;
            output.replaceChildren();
            showValue(reply.answer, "模型回答");
            for (const layout of reply.layouts || []) {
              showValue(JSON.stringify(layout, null, 2), "布局提案");
            }
            for (const draft of reply.drafts || []) {
              showValue(JSON.stringify(draft, null, 2), "关键帧草稿");
              const save = document.createElement("button");
              save.type = "button";
              save.className = "scene-button";
              save.dataset.sceneOperation = "";
              save.textContent = "另存这份草稿为 XML";
              save.addEventListener("click", () => void run(async () => {
                const path = await api.KKAIExportDraft(sceneId, JSON.stringify(draft));
                if (path) showDialog("已导出草稿", path);
              }, "草稿导出失败"));
              output.append(save);
            }
          } catch (error) {
            output.textContent = error?.message || String(error);
          }
        }, "场景查询失败");
      });
    }
