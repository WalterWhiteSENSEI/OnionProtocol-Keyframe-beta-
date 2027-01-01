    if (typeof api?.KKAIAsk === "function" && details()?.isScene) {
      // Overlay-only labels. Prefer upstream catalog entries if they become available.
      const messages = {
        "zh-CN": {
          preflight: "轨道预检", execution: "工作室执行回执",
          title: "KKAI 场景助手（验证版）", question: "场景问题", ask: "提问",
          note: "问题和查询到的场景数据会发给已配置的模型。每次提问都从原卡开始。",
          example: "哪些镜头有视角关键帧？", querying: "正在查询场景…", failed: "场景查询失败",
          answer: "模型回答", layout: "布局提案", draft: "关键帧草稿", fullBody: "全身动作草稿",
          save: "另存为 XML", saved: "草稿已导出", saveFailed: "草稿导出失败"
        },
        "zh-TW": {
          preflight: "軌道預檢", execution: "工作室執行結果",
          title: "KKAI 場景助手（驗證版）", question: "場景問題", ask: "提問",
          note: "問題與查詢到的場景資料會傳送給已設定的模型。每次提問都從原卡開始。",
          example: "哪些鏡頭有視角關鍵影格？", querying: "正在查詢場景…", failed: "場景查詢失敗",
          answer: "模型回答", layout: "配置提案", draft: "關鍵影格草稿", fullBody: "全身動作草稿",
          save: "另存為 XML", saved: "已匯出草稿", saveFailed: "草稿匯出失敗"
        },
        "en-US": {
          preflight: "Track preflight", execution: "Studio execution result",
          title: "KKAI scene assistant (preview)", question: "Scene question", ask: "Ask",
          note: "Your question and retrieved scene data go to the configured model. Each question starts from the original card.",
          example: "Which cameras have field of view keyframes?", querying: "Checking the scene…", failed: "Scene query failed",
          answer: "Model response", layout: "Layout proposal", draft: "Keyframe draft", fullBody: "Full-body motion draft",
          save: "Save as XML", saved: "Draft exported", saveFailed: "Draft export failed"
        },
        "ja-JP": {
          preflight: "トラックの事前確認", execution: "スタジオの実行結果",
          title: "KKAI シーンアシスタント（検証版）", question: "シーンへの質問", ask: "質問する",
          note: "質問と取得したシーンデータは設定済みのモデルに送信されます。毎回元のカードを参照します。",
          example: "画角のキーフレームがあるカメラは？", querying: "シーンを確認中…", failed: "シーンの照会に失敗しました",
          answer: "モデルの回答", layout: "配置案", draft: "キーフレーム案", fullBody: "全身モーション案",
          save: "XML で保存", saved: "書き出しました", saveFailed: "書き出しに失敗しました"
        },
        "ko-KR": {
          preflight: "트랙 사전 확인", execution: "스튜디오 실행 결과",
          title: "KKAI 장면 도우미 (시험판)", question: "장면 질문", ask: "질문하기",
          note: "질문과 조회한 장면 데이터는 설정된 모델로 전송됩니다. 질문할 때마다 원본 카드를 사용합니다.",
          example: "어떤 카메라에 화각 키프레임이 있나요?", querying: "장면 확인 중…", failed: "장면 조회 실패",
          answer: "모델 답변", layout: "배치 제안", draft: "키프레임 초안", fullBody: "전신 동작 초안",
          save: "XML로 저장", saved: "초안을 내보냈습니다", saveFailed: "초안 내보내기 실패"
        },
        "ru-RU": {
          preflight: "Проверка дорожек", execution: "Результат выполнения в студии",
          title: "Помощник KKAI по сценам (тестовая версия)", question: "Вопрос о сцене", ask: "Спросить",
          note: "Вопрос и полученные данные сцены отправляются настроенной модели. Каждый запрос использует исходную карточку.",
          example: "У каких камер есть ключевые кадры угла обзора?", querying: "Проверяем сцену…", failed: "Ошибка запроса сцены",
          answer: "Ответ модели", layout: "Вариант расстановки", draft: "Черновик ключевых кадров", fullBody: "Черновик движения всего тела",
          save: "Сохранить как XML", saved: "Черновик экспортирован", saveFailed: "Ошибка экспорта черновика"
        }
      };
      const label = key => t("scenes.kkai." + key, {}, (messages[document.documentElement.lang] || messages["en-US"])[key]);
      const {present} = window.onionI18n;
      const scene = result;
      const section = document.createElement("details");
      section.className = "scene-disclosure";
      section.innerHTML = '<summary></summary><p class="scene-note"></p>' +
        '<form class="scene-tree-tools"><input type="text" required>' +
        '<button type="submit" class="scene-button" data-scene-operation></button></form>' +
        '<div aria-live="polite"></div>';
      panel.append(section);
      const form = section.querySelector("form");
      const input = form.querySelector("input");
      const output = section.querySelector("[aria-live]");
      const current = () => scene === result && section.isConnected && !pendingBrowser;
      // present refreshes on locale changes, preserving the question, selection and pending task.
      present(section.querySelector("summary"), () => {
        input.setAttribute("aria-label", label("question"));
        input.placeholder = label("example");
        return label("title");
      });
      present(section.querySelector("p"), () => label("note"));
      present(form.querySelector("button"), () => label("ask"));

      function showValue(value, key) {
        const field = document.createElement("label");
        const caption = document.createElement("span");
        caption.className = "scene-note";
        present(caption, () => label(key));
        const area = document.createElement("textarea");
        area.className = "scene-report scene-mono";
        area.dataset.onionLiteral = "";
        area.readOnly = true;
        area.value = value;
        field.append(caption, area);
        output.append(field);
      }

      function showDraft(draft) {
        const rawDraft = JSON.stringify(draft);
        showValue(JSON.stringify(draft, null, 2), "draft");
        if (typeof api.KKAIExportDraft !== "function") return;
        const save = document.createElement("button");
        save.type = "button";
        save.className = "scene-button";
        save.dataset.sceneOperation = "";
        save.innerHTML = symbol("download") + "<span></span>";
        present(save.lastElementChild, () => label("save"));
        save.addEventListener("click", () => {
          if (!current() || !save.isConnected || busy) return;
          void run(async () => {
            try {
              const path = await api.KKAIExportDraft(scene.id, rawDraft);
              if (path && current()) showDialog(label("saved"), path);
            } catch (error) {
              if (current()) throw error;
            }
          }, label("saveFailed"));
        });
        output.append(save);
      }

      form.addEventListener("submit", event => {
        event.preventDefault();
        const prompt = input.value.trim();
        if (!prompt || busy || !current()) return;
        void run(async () => {
          const status = document.createElement("span");
          present(status, () => label("querying"));
          output.replaceChildren(status);
          try {
            const reply = await api.KKAIAsk(scene.id, prompt);
            if (!current()) return;
            output.replaceChildren();
            if (reply.answer) showValue(reply.answer, "answer");
            for (const check of reply.preflights || []) showValue(JSON.stringify(check, null, 2), "preflight");
            for (const receipt of reply.executions || []) showValue(JSON.stringify(receipt, null, 2), "execution");
            for (const layout of reply.layouts || []) showValue(JSON.stringify(layout, null, 2), "layout");
            for (const draft of reply.drafts || []) showDraft(draft);
            for (const motion of reply.fullBody || []) showValue(JSON.stringify(motion, null, 2), "fullBody");
            if (!output.hasChildNodes()) {
              present(status, () => label("failed"));
              output.append(status);
            }
          } catch (error) {
            if (!current()) return;
            const detail = document.createElement("span");
            detail.dataset.onionLiteral = "";
            detail.textContent = " · " + (error?.message || String(error));
            present(status, () => label("failed"));
            output.replaceChildren(status, detail);
          } finally {
            if (!current()) status.remove();
          }
        }, label("failed"));
      });
    }
