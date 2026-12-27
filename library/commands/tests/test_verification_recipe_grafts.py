#!/usr/bin/env python3
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _pr_review_contract_loader import load_pr_review_command


ROOT = Path(__file__).resolve().parents[2]
REFERENCE = 'references/verification-recipes-and-probes.md'
POINTER = f'~/.claude/{REFERENCE}'


def section(text, start, end=None):
  value = text[text.index(start):]
  return value[:value.index(end)] if end else value


class VerificationRecipeGrafts(unittest.TestCase):
  @classmethod
  def setUpClass(cls):
    cls.reference = (ROOT / REFERENCE).read_text()
    cls.e2e = (ROOT / 'skills/e2e-explore-then-batch/SKILL.md').read_text()
    cls.implement = (ROOT / 'skills/implement/SKILL.md').read_text()
    cls.review = load_pr_review_command(ROOT / 'commands/pr-review.md')

  def test_e2e_both_exit_paths_read_the_shared_recipe(self):
    for start, end in (
      ('## Step 2 —', '## Step 2.5 —'),
      ('## Step 3 —', '## 踩過的坑'),
    ):
      with self.subTest(start=start):
        body = section(self.e2e, start, end)
        self.assertIn(POINTER, body)
        self.assertIn('如果本', body)
        self.assertIn('清理', body)
        self.assertIn('驗證配方維護', body)

  def test_implement_closeout_keeps_both_conditional_branches(self):
    body = section(self.implement, '## 3. Close out')
    recipe = section(body, '3. ', '4. Review the work')
    review = section(body, '4. Review the work', '5. Receive the review')
    self.assertIn(POINTER, recipe)
    self.assertIn('已有可重用驗證配方', recipe)
    self.assertIn('尚未證明的行為事實', review)
    self.assertIn(POINTER, review)
    self.assertIn('不另開 review 輪', review)

  def test_pr_review_passes_text_to_existing_verifiers(self):
    body = section(self.review, '## Step 4: Cross-Axis Verification Pass', '### Step 4.1:')
    for expected in (POINTER, '4.1／4.2', '該段原文附入同一份核驗 prompt',
                     '沿用 selected findings', '不加 reviewer 或新一輪', 'INCONCLUSIVE'):
      with self.subTest(expected=expected):
        self.assertIn(expected, body)

  def test_recipe_reuses_assets_and_preserves_evidence(self):
    body = section(self.reference, '## 驗證配方維護', '## 安全假設 probe')
    for expected in ('不建立空索引', '已有正本就引用', '未實跑的入口標未驗證',
                     '不為此另造 doctor', '清理後實際確認仍可讀', '不重跑'):
      with self.subTest(expected=expected):
        self.assertIn(expected, body)

  def test_comparator_check_is_conditional_and_preserves_approved_inputs(self):
    body = section(self.reference, '## 驗證配方維護', '## 安全假設 probe')
    for expected in ('新增、改動或有具體疑點', '判 PASS 前', '隔離副本',
                     '同一比較入口、遮蔽與容差設定', '確認有實際比較且回報差異',
                     '不改產品、原始預期或批准設定', '這條驗證未成立',
                     '有效同題證據可沿用', '再接清理'):
      with self.subTest(expected=expected):
        self.assertIn(expected, body)

  def test_regression_path_reads_the_comparator_check_before_pass(self):
    body = (ROOT / 'skills/implement/references/regression-closeout.md').read_text()
    check = section(body, '5. ', '6. ')
    self.assertIn('新增、改動或有具體疑點', check)
    self.assertIn('判 PASS 前讀', check)
    self.assertIn(f'/{REFERENCE}', check)
    self.assertIn('不新增固定 mutation 關卡', check)

  def test_probe_preserves_authority_and_reuses_evidence(self):
    body = section(self.reference, '## 安全假設 probe', '## 效能宣稱核驗')
    for expected in ('尚未證明', '執行上限', '釘定依賴版本', '真實模組',
                     '不要 mock', '不自行擴權', '不自動授權修 code', '證據沒變就沿用'):
      with self.subTest(expected=expected):
        self.assertIn(expected, body)

  def test_benchmark_visual_state_and_history_sections_exist(self):
    perf = section(self.reference, '## 效能宣稱核驗', '## 視覺零漂移基準鎖定')
    for expected in ('計時區間內工作真發生且 0 報錯', '正式環境參數與入口對齊',
                     'A/B 交錯重跑與瓶頸點名', '單變量控制', '/hillclimb'):
      with self.subTest(expected=expected):
        self.assertIn(expected, perf)
    visual = section(self.reference, '## 視覺零漂移基準鎖定', '## 不變量驗證')
    for expected in ('換底層技術／重構但要求畫面維持一模一樣', '基準截圖或終端輸出', '零非預期視覺漂移'):
      with self.subTest(expected=expected):
        self.assertIn(expected, visual)
    state = section(self.reference, '## 狀態與併發三版核驗', '## 程式碼歷史動機追查')
    for expected in ('第一版（巡檢）', '第二版（掃描＋巡檢）', '第三版（掃描＋模型窮舉）',
                     '巡檢要涵蓋清單上每個狀態與故障點', '直接呼叫上線程式的判斷純函式',
                     '四項都有才寫成「確認」', '逐字引用被違反的規格句', '現在是紅燈',
                     '正式程式哪一行會寫出它', '不是寫報告的人', '範圍限本票改到的檔案',
                     'agent-dispatch Step 0', 'state-machine-scan-brief-template.md',
                     '在指定模型、假設與步數界限內成立'):
      with self.subTest(expected=expected):
        self.assertIn(expected, state)
    history = section(self.reference, '## 程式碼歷史動機追查', '## trial 觀察')
    for expected in ('git blame -L', 'git log -S', '當初為何加入', '目前由誰保證'):
      with self.subTest(expected=expected):
        self.assertIn(expected, history)

  def eval_recipe(self, title):
    before_pilot = self.reference.split('\n## 批次評測／Calibration')[0]
    self.assertIn('\n## 評測決策\n', before_pilot)
    decisions = before_pilot.split('\n## 評測決策\n')[1].split('\n## ')[0]
    heading = f'\n### {title}\n'
    self.assertEqual(decisions.count(heading), 1, title)
    return decisions.split(heading)[1].split('\n### ')[0]

  def test_state_verification_routes_before_method_selection_without_a_ticket(self):
    rules = (ROOT / 'rules/common/dispatch-and-verify.md').read_text()
    routes = [line for line in rules.splitlines() if f'`{POINTER}`「不變量驗證」' in line]
    self.assertEqual(len(routes), 1)
    for trigger in ('每次改碼前', '權限', '跨端契約', '形式化驗證', '狀態轉換', '併發',
                    '研究', '評測', '直接實作', '即使不改碼', '選驗證方法前讀', '純概念'):
      self.assertIn(trigger, routes[0])
    intro = section(self.reference, '## 狀態與併發三版核驗', '1. 第一版')
    for decision in ('具體交錯順序風險與待證不變量', '單獨掃描', '第 5 點', '不變量驗證'):
      self.assertIn(decision, intro)
    self.assertNotIn('首次決定驗證方式前，只問使用者一次', intro)

  def test_invariant_selection_reuses_real_stops_and_existing_authority(self):
    body = section(self.reference, '## 不變量驗證', '## 狀態與併發三版核驗')
    for decision in ('不重複詢問', '不自行降級', '重大成本', '新增依賴', '規格不明',
                     '本來就要等', '同一輪', '等答', '沒有票', '自選', '不另設停點',
                     '權限', '跨端契約', '機器證明', '測試入口不是證明器', '有限窮舉', '性質測試',
                     '真實程式', '同版同範圍', '不能覆蓋測試豁免'):
      with self.subTest(decision=decision):
        self.assertIn(decision, body)

  def test_invariant_changes_compare_the_original_check_before_pass(self):
    body = section(self.reference, '## 不變量驗證', '### 操作序列測試')
    before = section(body, '1. **辨認規則**', '2. **決定是否問**')
    after = section(body, '4. **執行與歸因**', '**首抓**')
    for term in ('既有不變量檢查', '改前', '未提交', '判定函式', '適用範圍'):
      self.assertIn(term, before)
    for term in ('判 PASS 前', 'diff -u', '原反例', '規格', '未驗證', 'Verification Log'):
      self.assertIn(term, after)

  def test_invariant_plan_and_evidence_follow_both_testing_modes(self):
    spec = (ROOT / 'skills/to-spec/SKILL.md').read_text()
    for stage in (section(spec, '2. 擬定測試 seam', '2a. **ADR'),
                  section(self.implement, '## 1. Preflight', '## 2. Work the frontier')):
      self.assertIn(f'`{POINTER}`「不變量驗證」', stage)
    self.assertIn('不變量', section(spec, '\n## Testing Decisions', '\n## Out of Scope'))
    questions = section(self.implement, '收集待答題：', '## 2. Work the frontier')
    self.assertNotIn('於唯一一輪順問「第一版', self.implement)
    self.assertRegex(questions, r'無其他待答題.*自選')
    self.assertRegex(questions, r'要問測試模式.*同一輪合問.*等答')
    self.assertIn('不變量驗證', section(self.implement, '**Common per-ticket recipe**', '**Inline mode**'))
    body = section(self.reference, '## 不變量驗證', '## 狀態與併發三版核驗')
    for label in ('Verification Log', '首抓', '補防', '先後不明', '故意改壞', '未驗', '耗時', '額度', '未知'):
      with self.subTest(label=label):
        self.assertIn(label, body)

  def test_pbt_ids_are_only_for_the_selected_or_required_properties(self):
    spec = (ROOT / 'skills/to-spec/SKILL.md').read_text()
    draft = section(spec, '3. Draft the spec', '3a. **Behavior')
    self.assertRegex(draft, r'已核准.*P1\.\.Pn.*保留')
    self.assertRegex(draft, r'只有.*選用性質測試.*才.*P1\.\.Pn')

  def test_invariant_handoff_precedes_dispatch_and_reaches_closeout(self):
    record = section(self.implement, '**選路接線', '2. **Create decision manifest')
    self.assertRegex(record, r'Verification Log.*不變量.*驗法.*範圍.*來源')
    ticket = section(self.implement, '**Common per-ticket recipe**', '**Inline mode**')
    self.assertRegex(ticket, r'派工.*(驗法|方法).*範圍')
    closeout = section(section(self.implement, '## 3. Close out'), '3. ', '4. Review the work')
    self.assertRegex(closeout, r'不變量驗證.*實際範圍.*首抓.*補防')
    self.assertIn('狀態與併發三版核驗', closeout)

  def test_invariant_fallback_interleaving_and_attribution_are_scoped(self):
    body = section(self.reference, '## 不變量驗證', '## 狀態與併發三版核驗')
    choice = section(body, '2. **', '3. **')
    self.assertRegex(choice, r'指定.*不自行降級')
    self.assertRegex(choice, r'自選.*無法執行.*原驗收.*改選.*原因')
    order = section(body, '**事件交錯**', '**非交錯')
    self.assertRegex(order, r'先後.*預算.*第三版.*回放')
    attribution = section(body, '**首抓**')
    self.assertRegex(attribution, r'未實作.*不算首抓')
    self.assertRegex(attribution, r'先後不明.*歸\*\*補防\*\*')

  def test_eval_routing_precedes_batch_pilot(self):
    rules = (ROOT / 'rules/common/dispatch-and-verify.md').read_text()
    triggers = [line for line in rules.split('跑 ≥5 題批次評測')[0].splitlines()
                if f'{POINTER}`「評測決策」' in line]
    self.assertEqual(len(triggers), 1)
    for use in ('替換回測', '為紅線正式判分', '改變 agent', '調優或選版', '該步驟前讀',
                '如果正式回測靠 AI 判紅線，就在回測開始前讀「正式判分」',
                '用途改變', '普通工作、純排版或只查成績不觸發'):
      self.assertIn(use, triggers[0])
    intro = section(self.reference, '## 評測決策', '### 替換模型')
    self.assertIn('這裡不授權派工、加考、試用或切換', intro)
    self.assertIn('跑 ≥5 題批次評測', rules)
    pilot = section(self.reference, '## 批次評測／Calibration', '## 程式碼品質簡單版')
    self.assertIn('少於 5 題的小型探測不觸發', pilot)

  def test_replacement_consults_task_limits_before_comparing(self):
    limits = self.eval_recipe('替換模型')
    for expected in ('適用範圍', '只在明確取代的範圍', '不按日期或寬嚴', '相容的條件沿用，不重問',
                     '只問未定或仍衝突', '等使用者確認', '缺資料先查', '不得抵銷紅線退化',
                     '不代表任務等效'):
      self.assertIn(expected, limits)

  def test_formal_grading_needs_compatible_input_and_both_controls(self):
    grading = self.eval_recipe('正式判分')
    for expected in ('已知事件', '不能當作零違規', '不另派 AI', '不論題數', '已知違規與正常對照',
                     '回測前逐條查', '漏放、誤擋、無法判定', '缺任一方向、判法已變或已知誤判未解',
                     '不得據此放行', '不自動補考'):
      self.assertIn(expected, grading)

  def test_trial_exception_respects_the_original_stop(self):
    behavior = self.eval_recipe('行為改動')
    for expected in ('優先做同情境前後對照', '停下交回', '舊版實跑未重現',
                     '原流程允許、已授權、可逆且不涉紅線', '主動驗證未能證實',
                     '試用不等於有效或正式採用', '不算對照成功',
                     '回放失真、請求失敗或已有反證，分別保留限制、錯誤或反證，不適用上述試用例外'):
      self.assertIn(expected, behavior)
    creator = (ROOT / 'skills/skill-creator/SKILL.md').read_text()
    self.assertIn('stop the loop: do not run GREEN or REFACTOR', creator)

  def test_tuning_separates_retention_from_adoption(self):
    entry = (ROOT / 'skills/hillclimb/SKILL.md').read_text()
    self.assertIn(f'固定題組前讀 `{POINTER}`「調優與選版」', section(entry, '### 1. Pin', '1. Identify'))
    tuning = self.eval_recipe('調優與選版')
    for expected in ('單次修錯可只做前後對照', '同一事件的改寫或衍生材料都只作回歸',
                     '沒有新題只報已知案例', '`keep` 只暫留候選', '未見題達到既定門檻後',
                     '才可提議正式採用', '仍須原有批准'):
      self.assertIn(expected, tuning)

  def test_trial_observation_uses_opportunities_not_session_count(self):
    entry = (ROOT / 'rules/common/trial-observation.md').read_text()
    self.assertIn(f'寫明細前讀 `{POINTER}`「試用判讀」；如果回看試用，就在判讀成效前讀同段', entry)
    observation = self.eval_recipe('試用判讀')
    for expected in ('預期收益、適用機會與副作用', '沒有機會，效果尚未驗證', '機會數不明',
                     '證據不足', '不推斷未執行', '分報實際收益、副作用與歸因限制'):
      self.assertIn(expected, observation)
    self.assertIn('樣本不足時照常跑 review 並「延一輪」', entry)

  def test_observation_uses_existing_artifacts_without_empty_rows(self):
    body = section(self.reference, '## trial 觀察')
    for expected in ('既有 trajectory', 'Verification Log', '沒有增量',
                     '未命中不加空欄', '不另開日誌', '不把合成演練算自然使用'):
      with self.subTest(expected=expected):
        self.assertIn(expected, body)


if __name__ == '__main__':
  unittest.main()
