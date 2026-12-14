<?php
declare(strict_types=1);

use Workwell\Http;
use Workwell\Model;

require dirname(__DIR__) . '/vendor/autoload.php';

$model = new Model();
$cases = Http::asset('parity');
$results = $model->predict($cases['rows']);
foreach ($cases['expected'] as $index => $expected) {
    if ($results['predictions'][$index] != $expected) {
        throw new RuntimeException("Model output mismatch at sample $index.");
    }
}
echo "Verified {$results['count']} PHP predictions against scikit-learn.\n";
