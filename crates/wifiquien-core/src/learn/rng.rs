//! Azar reproducible (SplitMix64): con la misma semilla salen siempre los mismos ejercicios, en cualquier equipo
//! y en cualquier versión. Por eso no se usa el generador de `rand`, que puede cambiar entre versiones.

pub struct Rng(u64);

impl Rng {
    pub fn new(seed: u64) -> Self {
        Self(seed ^ 0x5EED_0F01_F1F1_0001)
    }

    /// Semilla al azar (para lo que no tiene que repetirse).
    pub fn random_seed() -> Self {
        Self::new(rand::random())
    }

    pub fn next_u64(&mut self) -> u64 {
        self.0 = self.0.wrapping_add(0x9E37_79B9_7F4A_7C15);
        let mut z = self.0;
        z = (z ^ (z >> 30)).wrapping_mul(0xBF58_476D_1CE4_E5B9);
        z = (z ^ (z >> 27)).wrapping_mul(0x94D0_49BB_1331_11EB);
        z ^ (z >> 31)
    }

    /// Número en [0, n).
    pub fn below(&mut self, n: u64) -> u64 {
        if n == 0 { 0 } else { self.next_u64() % n }
    }

    /// Entero en [a, b], los dos incluidos.
    pub fn randint(&mut self, a: i64, b: i64) -> i64 {
        if b <= a {
            return a;
        }
        a + self.below((b - a + 1) as u64) as i64
    }

    /// Decimal en [0, 1).
    pub fn random(&mut self) -> f64 {
        (self.next_u64() >> 11) as f64 / (1u64 << 53) as f64
    }

    pub fn choice<T: Clone>(&mut self, items: &[T]) -> T {
        items[self.below(items.len() as u64) as usize].clone()
    }

    pub fn shuffle<T>(&mut self, items: &mut [T]) {
        for i in (1..items.len()).rev() {
            let j = self.below(i as u64 + 1) as usize;
            items.swap(i, j);
        }
    }

    /// `k` elementos distintos al azar (en orden aleatorio).
    pub fn sample<T: Clone>(&mut self, items: &[T], k: usize) -> Vec<T> {
        let mut all = items.to_vec();
        self.shuffle(&mut all);
        all.truncate(k);
        all
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn misma_semilla_mismos_numeros() {
        let a: Vec<i64> = (0..20).scan(Rng::new(42), |r, _| Some(r.randint(1, 100))).collect();
        let b: Vec<i64> = (0..20).scan(Rng::new(42), |r, _| Some(r.randint(1, 100))).collect();
        assert_eq!(a, b);
        assert!(a.iter().all(|x| (1..=100).contains(x)));
    }
}
