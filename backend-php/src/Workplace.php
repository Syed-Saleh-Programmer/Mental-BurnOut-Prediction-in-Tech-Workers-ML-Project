<?php
declare(strict_types=1);

namespace Workwell;

final class Workplace
{
    private array $data;
    private array $guidance;
    private string $key;

    public function __construct()
    {
        $this->data = json_decode(file_get_contents(Http::ROOT . '/data/demo/workplace_research.json'),
            true, flags: JSON_THROW_ON_ERROR);
        $this->guidance = Http::asset('guidance');
        $this->key = trim(getenv('GROQ_API_KEY') ?: '');
    }

    public function catalog(): array
    {
        $cohorts = [];
        foreach ($this->data['cohorts'] as $cohort) {
            $cohorts[] = array_intersect_key($cohort, array_flip(['id', 'label', 'n']));
        }
        return [
            'study' => $this->data['study'], 'models' => $this->data['models'], 'samples' => $this->data['samples'],
            'cohorts' => $cohorts, 'guidance' => ['configured' => $this->key !== '', 'models' => $this->guidance['models']],
        ];
    }

    public function evidence(): array
    {
        return $this->data['evidence'];
    }

    public function example(): array
    {
        Http::check(isset($_GET['model'], $_GET['sample']), 'Choose a model and sample.');
        $model = Http::query('model', max: 100);
        $sample = Http::query('sample', max: 24);
        $example = $this->data['examples'][$model][$sample] ?? throw new ApiError(404, 'This example does not exist.');
        return compact('model', 'sample') + $example;
    }

    public function cohort(string $id): array
    {
        return $this->data['cohorts'][$id] ?? throw new ApiError(404, 'This preloaded sample does not exist.');
    }

    /** Only precomputed aggregate study context can reach the provider. */
    private function generate(string $model, array $context): ?array
    {
        $instructions = 'Write a short, practical workplace support plan using only the supplied aggregate study context. '
            . 'Choose two or three distinct topics. For each, give a team-level change and a safe way to check progress. '
            . 'Treat synthetic model contrasts as exploratory associations. Near-zero results are weak evidence. '
            . 'Avoid numerical scores, benefit estimates, causal claims, diagnoses, individual employment decisions '
            . 'and flight risk labels. Use everyday words and short sentences.';
        $payload = [
            'model' => $model, 'reasoning_effort' => 'low', 'max_completion_tokens' => 1800,
            'messages' => [
                ['role' => 'system', 'content' => $instructions],
                ['role' => 'user', 'content' => json_encode($context, JSON_THROW_ON_ERROR)],
            ],
            'response_format' => ['type' => 'json_schema', 'json_schema' => [
                'name' => 'workplace_support_plan', 'strict' => true, 'schema' => $this->guidance['schema'],
            ]],
        ];
        $response = '';
        $request = curl_init('https://api.groq.com/openai/v1/chat/completions');
        curl_setopt_array($request, [
            CURLOPT_HTTPHEADER => ['Content-Type: application/json', 'Accept: application/json',
                'Authorization: Bearer ' . $this->key],
            CURLOPT_USERAGENT => 'Workwell/1.0', CURLOPT_TIMEOUT => 25, CURLOPT_FAILONERROR => true,
            CURLOPT_POSTFIELDS => json_encode($payload, JSON_THROW_ON_ERROR),
            CURLOPT_WRITEFUNCTION => static function ($handle, $chunk) use (&$response) {
                if (strlen($response) + strlen($chunk) > 1000000) {
                    return 0;
                }
                $response .= $chunk;
                return strlen($chunk);
            },
        ]);
        if (!curl_exec($request)) {
            return null;
        }
        $content = json_decode($response, true)['choices'][0]['message']['content'] ?? null;
        $plan = is_string($content) ? json_decode($content, true) : null;
        $actions = $plan['actions'] ?? null;
        if (!is_array($actions) || !array_is_list($actions) || count($plan) !== 1 || !in_array(count($actions), [2, 3])) {
            return null;
        }
        $seen = [];
        foreach ($actions as $item) {
            $topic = $item['topic'] ?? null;
            if (!is_string($topic) || !isset($this->guidance['topics'][$topic]) || isset($seen[$topic]) || count($item) !== 3) {
                return null;
            }
            $seen[$topic] = true;
            foreach (['action', 'check'] as $key) {
                if (!is_string($item[$key] ?? null) || mb_strlen(trim($item[$key])) < 6 || mb_strlen($item[$key]) > 440) {
                    return null;
                }
            }
        }
        return $actions;
    }

    public function recommendations(): array
    {
        $input = Http::body(['cohort'], ['model']);
        $cohort = $input['cohort'];
        $models = $this->guidance['models'];
        $model = ($input + ['model' => $models[0]])['model'];
        Http::check(in_array($model, $models, true), 'Unknown model.');
        Http::check(is_string($cohort) && $cohort !== '' && mb_strlen($cohort) <= 24, 'Choose a valid sample.');
        $context = $this->guidance['contexts'][$cohort] ?? throw new ApiError(404, 'This preloaded sample does not exist.');
        $factors = array_column($context['factors'], null, 'topic');
        $actions = $this->key !== '' ? $this->generate($model, $context) : null;
        $generated = $actions !== null;
        if (!$generated) {
            $actions = [];
            $rank = fn($row) => max(0, -($row['modeled_burnout_difference'] ?? 0) / 10,
                -($row['modeled_intention_difference'] ?? 0));
            uasort($factors, fn($a, $b) => $rank($b) <=> $rank($a));
            foreach (array_slice($factors, 0, 3) as $topic => $factor) {
                $definition = $this->guidance['topics'][$topic];
                $actions[] = ['topic' => $topic, 'action' => $definition['action'], 'check' => $definition['check']];
            }
        }
        return [
            'cohort' => $cohort, 'source' => $generated ? 'groq' : 'study', 'model' => $generated ? $model : null,
            'status' => $generated ? 'generated' : ($this->key !== '' ? 'provider_unavailable' : 'not_configured'),
            'actions' => array_map(fn($item) => $item + [
                'title' => $this->guidance['topics'][$item['topic']]['title'], 'evidence' => $factors[$item['topic']],
            ], $actions),
        ];
    }
}
