import 'package:flutter/material.dart';
import 'package:flutter_bloc/flutter_bloc.dart';
import 'package:go_router/go_router.dart';

// --- State Management (BLoC) ---

sealed class CounterEvent {
  const CounterEvent();
}

class Increment extends CounterEvent {
  const Increment();
}

class Decrement extends CounterEvent {
  const Decrement();
}

class LoadHistory extends CounterEvent {
  const LoadHistory();
}

class CounterState {
  final int count;
  final List<String> history;

  const CounterState({required this.count, required this.history});

  CounterState copyWith({
    int? count,
    List<String>? history,
  }) {
    return CounterState(
      count: count ?? this.count,
      history: history ?? this.history,
    );
  }
}

class CounterBloc extends Bloc<CounterEvent, CounterState> {
  CounterBloc() : super(const CounterState(count: 0, history: [])) {
    on<Increment>((event, emit) {
      emit(state.copyWith(count: state.count + 1, history: [...state.history, '+1']));
    });
    on<Decrement>((event, emit) {
      emit(state.copyWith(count: state.count - 1, history: [...state.history, '-1']));
    });
    on<LoadHistory>((event, emit) {
      // Simulate loading history (in a real app, this would come from a database/API)
      // Don't modify the history here, it should be managed by increment and decrement
      emit(state);
    });
  }
}

// --- Navigation (go_router) ---

final appRouter = GoRouter(
  routes: <GoRoute>[
    GoRoute(
      path: '/',
      builder: (context, state) => const HomeScreen(),
    ),
    GoRoute(
      path: '/history',
      builder: (context, state) => const HistoryScreen(),
    ),
  ],
);

// --- Screens ---

class HomeScreen extends StatelessWidget {
  const HomeScreen({super.key});

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Counter App')),
      body: Center(
        child: Column(
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            BlocBuilder<CounterBloc, CounterState>(
              buildWhen: (prevState, currentState) => prevState.count != currentState.count,
              builder: (context, state) {
                return Text(
                  'Count: ${state.count}',
                  style: const TextStyle(fontSize: 24),
                );
              },
            ),
            const SizedBox(height: 20),
            Row(
              mainAxisAlignment: MainAxisAlignment.spaceEvenly,
              children: [
                ElevatedButton(
                  onPressed: () => BlocProvider.of<CounterBloc>(context).add(Increment()),
                  child: const Text('+1'),
                ),
                ElevatedButton(
                  onPressed: () => BlocProvider.of<CounterBloc>(context).add(Decrement()),
                  child: const Text('-1'),
                ),
              ],
            ),
            const SizedBox(height: 20),
            ElevatedButton(
              onPressed: () => GoRouter.of(context).push('/history'),
              child: const Text('History'),
            ),
          ],
        ),
      ),
    );
  }
}

class HistoryScreen extends StatelessWidget {
  const HistoryScreen({super.key});

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('History')),
      body: Center(
        child: Column(
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            BlocBuilder<CounterBloc, CounterState>(
              buildWhen: (prevState, currentState) => prevState.history != currentState.history,
              builder: (context, state) {
                return ListView.builder(
                  reverse: true, // Show the most recent changes first
                  itemCount: state.history.length,
                  itemBuilder: (context, index) {
                    return ListTile(
                      title: Text(state.history[index]),
                    );
                  },
                );
              },
            ),
            const SizedBox(height: 20),
            ElevatedButton(
              onPressed: () => GoRouter.of(context).push('/'),
              child: const Text('Back'),
            ),
          ],
        ),
      ),
    );
  }
}


// --- main.dart ---

void main() {
  runApp(
    BlocProvider(
      create: (context) => CounterBloc(),
      child: MaterialApp.router(
        routerDelegate: appRouter,
        theme: ThemeData(
          primarySwatch: Colors.blue,
        ),
        home: const HomeScreen(),
      ),
    ),
  );
}

// --- pubspec.yaml ---
/*
dependency:
  flutter:
    sdk: flutter
  flutter_bloc: ^8.1.3
  go_router: ^7.1.1
*/