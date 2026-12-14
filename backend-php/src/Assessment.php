<?php
declare(strict_types=1);

namespace Workwell;

final class Assessment
{
    private array $form;

    public function __construct()
    {
        $this->form = Http::asset('assessment');
    }

    private function values(mixed $input): array
    {
        $keys = array_column($this->form['factors'], 'id');
        $values = Http::fields($input, [], $keys) + array_fill_keys($keys, null);
        foreach ($this->form['factors'] as $factor) {
            $key = $factor['id'];
            $v = $values[$key];
            if ($v === null) {
                continue;
            }
            $numeric = $factor['kind'] === 'rating' ? is_int($v) : is_numeric($v);
            Http::check($numeric && $v >= $factor['min'] && $v <= $factor['max'], "Invalid value for $key.");
            $values[$key] = $v + 0;
        }
        return $values;
    }

    public function scenario(): array
    {
        $body = Http::body(['current', 'scenario']);
        $current = $this->values($body['current']);
        $planned = $this->values($body['scenario']);
        $comparisons = [];
        foreach ($this->form['factors'] as $factor) {
            $key = $factor['id'];
            $comparisons[] = $factor + ['current' => $current[$key], 'planned' => $planned[$key],
                'delta' => isset($current[$key], $planned[$key]) ? round($planned[$key] - $current[$key], 2) : null];
        }
        $suggestions = [];
        if (isset($planned['work_hours'])) {
            $suggestions[] = ['title' => 'Make your workload target concrete',
                'text' => "You chose a {$planned['work_hours']}-hour workweek. What priorities, staffing, or after-hours expectations would need to change to make this feasible?"];
        }
        if (isset($planned['sleep_hours'])) {
            $suggestions[] = ['title' => 'Plan time for recovery',
                'text' => "You chose {$planned['sleep_hours']} hours of nightly sleep. Consider which work or evening commitments affect the time you can set aside."];
        }
        if (isset($planned['manager_support']) || isset($planned['work_life_balance'])) {
            $suggestions[] = ['title' => 'Turn a target into a conversation',
                'text' => 'Choose one specific request or boundary to discuss, such as clearer priorities, a regular check-in, or agreed hours of availability.'];
        }
        if (!$suggestions) {
            $suggestions[] = ['title' => 'Choose one change to explore',
                'text' => 'Set a target that matters to you, then consider what support or practical changes it would require.'];
        }
        return compact('comparisons', 'suggestions') + [
            'method' => 'Scenario values are targets you selected. Differences compare your entries. Your measured CBI score is unchanged. This tool does not forecast future burnout.',
        ];
    }

    public function assess(): array
    {
        $body = Http::body(['burnout_answers'], ['wellbeing']);
        $answers = Http::fields($body['burnout_answers'], array_column($this->form['questions'], 'id'));
        $values = $this->values(array_key_exists('wellbeing', $body) ? $body['wellbeing'] : new \stdClass());
        $items = [];
        foreach ($this->form['questions'] as $question) {
            $answer = $answers[$question['id']];
            Http::check(is_int($answer) && $answer >= 0 && $answer <= 4, 'Each answer must be an integer from 0 to 4.');
            $items[] = [
                'id' => $question['id'], 'label' => $question['label'], 'question' => $question['text'],
                'answer' => $question['options'][$answer], 'reverse_scored' => $question['reverse'],
                'points' => ($question['reverse'] ? 4 - $answer : $answer) * 25,
            ];
        }
        $points = array_column($items, 'points');
        $factors = array_map(fn($f) => $f + ['value' => $values[$f['id']]], $this->form['factors']);
        $suggestions = [];
        if (max($points) >= 75) {
            $suggestions[] = ['title' => 'Talk about the strain you described',
                'text' => 'Some exhaustion responses are at the upper end of the scale. Consider talking with someone you trust, an occupational health service, or a qualified health professional if this is persistent or affecting daily life.'];
        }
        if ($values['stress'] >= 7) {
            $suggestions[] = ['title' => 'Name the main source of stress',
                'text' => "You rated work stress {$values['stress']}/10. Identify one demand, deadline, or uncertainty you would like help addressing."];
        }
        if (isset($values['sleep_hours']) && $values['sleep_hours'] < 7) {
            $suggestions[] = ['title' => 'Make room for rest',
                'text' => "You reported {$values['sleep_hours']} hours of sleep per night. Consider whether work schedules or after-hours demands are limiting time for rest. Seek qualified advice for ongoing sleep difficulties."];
        }
        if ($values['work_hours'] > 40) {
            $suggestions[] = ['title' => 'Review your working time',
                'text' => "You reported a {$values['work_hours']}-hour workweek. Consider discussing priorities, breaks, and after-hours expectations with your manager."];
        }
        foreach ([
            'work_life_balance' => ['Protect time outside work', 'work-life balance', 'Pick one boundary or scheduling change you would like to explore.'],
            'manager_support' => ['Find a workable source of support', 'manager support', 'Consider a specific request, such as clearer priorities or a regular check-in. A trusted colleague or employee support service may also help.'],
            'job_satisfaction' => ['Reflect on what would improve your work', 'job satisfaction', 'Write down one aspect of your role you would like to change and one you would like to keep.'],
        ] as $key => [$title, $label, $text]) {
            if (isset($values[$key]) && $values[$key] <= 4) {
                $suggestions[] = ['title' => $title, 'text' => "You rated $label {$values[$key]}/10. $text"];
            }
        }
        if (!$suggestions) {
            $suggestions[] = ['title' => 'Notice what helps you recover',
                'text' => 'Consider which routines, boundaries, and sources of support are working for you. A lower score does not rule out difficulties. Revisit this check-in if your experience changes.'];
        }
        return [
            'version' => $this->form['version'], 'method' => $this->form['method'],
            'attribution' => $this->form['attribution'], 'sources' => $this->form['sources'],
            'burnout' => ['instrument' => 'Copenhagen Burnout Inventory: work-related burnout',
                'score' => round(array_sum($points) / count($points), 2), 'scale_max' => 100, 'items' => $items],
            'factors' => $factors, 'suggestions' => $suggestions,
            'suggestion_method' => 'Suggestions use simple reflection rules based on CBI item scores of 75+, stress of 7+, sleep below 7 hours, a workweek above 40 hours, or balance/support/satisfaction ratings of 4 or below. These are prompts to reflect. They do not establish clinical cutoffs, legal limits, or predicted outcomes.',
            'privacy' => 'Answers are processed in memory and are not saved by this application.',
        ];
    }
}
